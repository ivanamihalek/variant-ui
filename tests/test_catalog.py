from pathlib import Path
from typing import Optional, Sequence

import pytest

from synthetic import MUTECT_TUMOR_NORMAL, write_dataset, write_vcf
from variant_ui.catalog import CatalogError, discover_datasets
from variant_ui.cli import main
from variant_ui.config import Settings, load_settings
from variant_ui.models import AnalysisType, Flavor, GenomeBuild, SampleRole


@pytest.mark.parametrize("flavors, preferred, unprioritized", [
    (("raw",), "raw", "raw"),
    (("annotated",), "annotated", "annotated"),
    (("prioritized",), "prioritized", None),
    (("raw", "annotated"), "annotated", "annotated"),
    (("raw", "prioritized"), "prioritized", "raw"),
    (("annotated", "prioritized"), "prioritized", "annotated"),
    (("raw", "annotated", "prioritized"), "prioritized", "annotated")])
def test_file_combinations(vcf_dir: Path, flavors: Sequence[str], preferred: str,
                           unprioritized: Optional[str]) -> None:
    write_dataset(vcf_dir, "x", flavors)
    [dataset] = discover_datasets(vcf_dir)
    assert dataset.base == dataset.title == "x"
    assert set(dataset.files) == set(flavors)
    assert dataset.preferred == preferred
    assert dataset.unprioritized == unprioritized


def test_empty_directory(vcf_dir: Path) -> None:
    assert discover_datasets(vcf_dir) == []


def test_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(CatalogError, match="No such file"):
        discover_datasets(tmp_path / "absent")


def test_dotted_base_names(vcf_dir: Path) -> None:
    write_dataset(vcf_dir, "HG002.v4.2")
    write_dataset(vcf_dir, "HG002", ("raw",))
    assert [(dataset.base, len(dataset.files)) for dataset in discover_datasets(vcf_dir)] == [("HG002", 1),
                                                                                              ("HG002.v4.2", 3)]


def test_compressed(vcf_dir: Path) -> None:
    write_vcf(vcf_dir / "x.annotated.vcf.gz", "annotated", "GRCh37")
    [dataset] = discover_datasets(vcf_dir)
    assert (dataset.base, dataset.preferred, dataset.build) == ("x", Flavor.ANNOTATED, GenomeBuild.GRCH37)


def test_plain_wins_over_compressed(vcf_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    write_vcf(vcf_dir / "x.vcf")
    write_vcf(vcf_dir / "x.vcf.gz")
    [dataset] = discover_datasets(vcf_dir)
    assert dataset.files[Flavor.RAW].path.name == "x.vcf"
    assert "both x.vcf and x.vcf.gz exist" in caplog.text


def test_ignored_entries(vcf_dir: Path) -> None:
    (vcf_dir / "folder.vcf").mkdir()
    write_vcf(vcf_dir / "folder.vcf" / "nested.vcf")
    write_vcf(vcf_dir / ".hidden.vcf")
    write_vcf(vcf_dir / ".vcf")
    (vcf_dir / "notes.txt").write_text("not a VCF")
    (vcf_dir / "broken.vcf").symlink_to(vcf_dir / "absent.vcf")
    assert discover_datasets(vcf_dir) == []


def test_symbolic_links(tmp_path: Path, vcf_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    outside = write_vcf(tmp_path / "outside.vcf")
    secret = tmp_path / "secret.toml"
    secret.write_text('title = "secret"')
    write_vcf(vcf_dir / "inside.vcf")
    (vcf_dir / "escaping.vcf").symlink_to(outside)
    (vcf_dir / "relative.vcf").symlink_to("../outside.vcf")
    (vcf_dir / "alias.vcf").symlink_to("inside.vcf")
    (vcf_dir / "inside.meta.toml").symlink_to(secret)
    datasets = discover_datasets(vcf_dir)
    assert [(dataset.base, dataset.title) for dataset in datasets] == [("alias", "alias"), ("inside", "inside")]
    assert "escaping.vcf: ignored" in caplog.text


def test_symbolic_link_to_vcf_dir(tmp_path: Path, vcf_dir: Path) -> None:
    write_vcf(vcf_dir / "x.vcf")
    (vcf_dir / "alias.vcf").symlink_to("x.vcf")
    link = tmp_path / "link"
    link.symlink_to(vcf_dir)
    assert len(discover_datasets(link)) == 2


def test_builds_disagree(vcf_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    write_dataset(vcf_dir, "x", ("raw",), "GRCh37")
    write_dataset(vcf_dir, "x", ("annotated",), "GRCh38")
    write_dataset(vcf_dir, "x", ("prioritized",), "other")
    [dataset] = discover_datasets(vcf_dir)
    assert dataset.files[Flavor.RAW].build == GenomeBuild.GRCH37
    assert dataset.files[Flavor.ANNOTATED].build == GenomeBuild.GRCH38
    assert dataset.files[Flavor.PRIORITIZED].build == GenomeBuild.UNKNOWN
    assert dataset.build == GenomeBuild.GRCH38
    assert "disagree on the genome build" in caplog.text


def test_somatic_evidence_in_any_file(vcf_dir: Path) -> None:
    samples = ("PT1_N", "PT1_T")
    write_dataset(vcf_dir, "x", ("raw",), samples=samples, extra_lines=MUTECT_TUMOR_NORMAL)
    write_dataset(vcf_dir, "x", ("prioritized",), samples=samples)
    [dataset] = discover_datasets(vcf_dir)
    assert dataset.analysis == AnalysisType.SOMATIC_TUMOR_NORMAL
    assert dataset.sample_roles == {"PT1_N": SampleRole.NORMAL, "PT1_T": SampleRole.TUMOR}


def test_undetermined_roles_warn(vcf_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    write_vcf(vcf_dir / "x.vcf", samples=("A", "B"), extra_lines=("##source=Mutect2",))
    [dataset] = discover_datasets(vcf_dir)
    assert dataset.sample_roles == {}
    assert "cannot tell the tumor sample" in caplog.text


def test_meta_overrides(vcf_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    write_dataset(vcf_dir, "x", samples=("A", "B"))
    (vcf_dir / "x.meta.toml").write_text('title = "Demo"\ndescription = "Text"\nbuild = "hg19"\n'
                                         'analysis = "somatic_tumor_normal"\ntumor_sample = "B"\nnormal_sample = "A"\n')
    [dataset] = discover_datasets(vcf_dir)
    assert (dataset.title, dataset.description, dataset.build) == ("Demo", "Text", GenomeBuild.GRCH37)
    assert {file.build for file in dataset.files.values()} == {GenomeBuild.GRCH37}
    assert dataset.analysis == AnalysisType.SOMATIC_TUMOR_NORMAL
    assert dataset.sample_roles == {"A": SampleRole.NORMAL, "B": SampleRole.TUMOR}
    assert not caplog.records


@pytest.mark.parametrize("content", [b"title = ", b"title = \"\xff\""])
def test_malformed_meta(vcf_dir: Path, caplog: pytest.LogCaptureFixture, content: bytes) -> None:
    write_vcf(vcf_dir / "x.vcf")
    (vcf_dir / "x.meta.toml").write_bytes(content)
    [dataset] = discover_datasets(vcf_dir)
    assert (dataset.title, dataset.build) == ("x", GenomeBuild.GRCH38)
    assert "x.meta.toml: ignored" in caplog.text


def test_invalid_meta_values(vcf_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    write_vcf(vcf_dir / "x.vcf")
    content = 'title = "Kept"\nbuild = "hg18"\nanalysis = 3\ntumour = "A"\n'
    (vcf_dir / "x.meta.toml").write_text(content)
    [dataset] = discover_datasets(vcf_dir)
    assert (dataset.title, dataset.build, dataset.analysis) == ("Kept", GenomeBuild.GRCH38, AnalysisType.GERMLINE)
    assert len(caplog.records) == 3


def test_meta_unknown_sample(vcf_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    write_vcf(vcf_dir / "x.vcf")
    (vcf_dir / "x.meta.toml").write_text('tumor_sample = "typo"')
    discover_datasets(vcf_dir)
    assert "there is no sample 'typo'" in caplog.text


@pytest.mark.parametrize("name", ["x.vcf", "x.vcf.gz"])
def test_unreadable_vcf_is_listed(vcf_dir: Path, caplog: pytest.LogCaptureFixture, name: str) -> None:
    (vcf_dir / name).write_bytes(b"\x00\xffnot a VCF")
    [dataset] = discover_datasets(vcf_dir)
    assert dataset.build == GenomeBuild.UNKNOWN
    assert "cannot read the header" in caplog.text


def test_list_command(example_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setenv("VARIANT_UI_VCF_DIR", str(example_dir))
    assert main(["list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == ["DATASET", "gene_demo", "germline.demo", "germline_grch37",
                                                   "tumor_normal", "tumor_only"]
    assert "somatic_tumor_normal" in lines[4] and "PT1_T (tumor)" in lines[4]


def test_list_command_missing_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                        capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setenv("VARIANT_UI_VCF_DIR", str(tmp_path / "absent"))
    assert main(["list"]) == 1
    assert "cannot read the VCF directory" in capsys.readouterr().err


def test_settings() -> None:
    environ = {"VARIANT_UI_VCF_DIR": "/v", "VARIANT_UI_INDEX_DIR": "/i", "VARIANT_UI_MAX_VARIANT_LENGTH": "5"}
    empty = {"VARIANT_UI_VCF_DIR": ""}
    invalid = {"VARIANT_UI_MAX_VARIANT_LENGTH": "ten"}
    assert load_settings(environ) == Settings(Path("/v"), Path("/i"), 5)
    assert load_settings(empty) == Settings()
    with pytest.raises(ValueError, match="positive whole number"):
        load_settings(invalid)
