import { expect, test } from 'vitest'
import { chromosomeOf, makeLinks, trimAlleles, type LinkSubject } from './links'

const SNV: LinkSubject = { build: 'GRCh38', contig: 'chr17', pos: 7675088, ref: 'C', alt: 'T', gene: 'TP53',
                           proteinAccession: null }
const GNOMAD = 'https://gnomad.broadinstitute.org'
const CLINVAR = 'https://www.ncbi.nlm.nih.gov/clinvar/?term='
const urls = (change: Partial<LinkSubject>) => makeLinks({ ...SNV, ...change }).links.map(({ url }) => decodeURIComponent(url))

test('an SNV in both builds, with and without chr', () => {
  const uniprot = 'https://www.uniprot.org/uniprotkb?query=(gene_exact:"TP53")+AND+(organism_id:9606)'
  expect(urls({})).toEqual([
    `${GNOMAD}/variant/17-7675088-C-T?dataset=gnomad_r4`, `${CLINVAR}17[chr]+AND+7675088[chrpos38]`,
    `${GNOMAD}/gene/TP53?dataset=gnomad_r4`, `${CLINVAR}TP53[gene]`, uniprot])
  expect(urls({ build: 'GRCh37', contig: '17', pos: 7578406 })).toEqual([
    `${GNOMAD}/variant/17-7578406-C-T?dataset=gnomad_r2_1`, `${CLINVAR}17[chr]+AND+7578406[chrpos37]`,
    `${GNOMAD}/gene/TP53?dataset=gnomad_r2_1`, `${CLINVAR}TP53[gene]`, uniprot])
  expect(urls({ contig: '17' })).toEqual(urls({}))
})

test('without a build only links by gene, and a reason', () => {
  const { links, notes } = makeLinks({ ...SNV, build: 'unknown' })
  expect(links.map(({ site }) => site)).toEqual(['ClinVar', 'UniProt'])
  expect(notes).toHaveLength(1)
  expect(notes[0]).toContain('build of this file is unknown')
})

test.each([
  [100, 'C', 'T', { pos: 100, ref: 'C', alt: 'T' }],
  [100, 'ACT', 'A', { pos: 100, ref: 'ACT', alt: 'A' }],
  [100, 'A', 'ACT', { pos: 100, ref: 'A', alt: 'ACT' }],
  // rows of sites with several alleles
  [100, 'CAA', 'CA', { pos: 100, ref: 'CA', alt: 'C' }],
  [100, 'GTC', 'GTA', { pos: 102, ref: 'C', alt: 'A' }],
  [100, 'GTTC', 'GTC', { pos: 100, ref: 'GT', alt: 'G' }],
  [100, 'AC', 'GT', { pos: 100, ref: 'AC', alt: 'GT' }],
])('shortest form of %i %s>%s', (pos, ref, alt, expected) => expect(trimAlleles(pos, ref, alt)).toEqual(expected))

test('indels', () => {
  const [gnomad, clinvar] = urls({ pos: 43124027, ref: 'ACT', alt: 'A' })
  expect(gnomad).toBe(`${GNOMAD}/variant/17-43124027-ACT-A?dataset=gnomad_r4`)
  expect(clinvar).toBe(`${CLINVAR}17[chr]+AND+43124027:43124029[chrpos38]`)
  expect(urls({ pos: 100, ref: 'CAA', alt: 'CA' })[0]).toBe(`${GNOMAD}/variant/17-100-CA-C?dataset=gnomad_r4`)
})

test('several neighboring bases lead to the position', () => {
  const { links, notes } = makeLinks({ ...SNV, ref: 'AC', alt: 'GT', pos: 100 })
  expect(links[0]!.url).toBe(`${GNOMAD}/region/17-100-101?dataset=gnomad_r4`)
  expect(notes[0]).toContain('one by one')
})

test('mitochondrial variants', () => {
  const mito = { pos: 3243, ref: 'A', alt: 'G', gene: null }
  for (const contig of ['chrM', 'MT']) {
    expect(urls({ ...mito, contig })).toEqual([
      `${GNOMAD}/variant/M-3243-A-G?dataset=gnomad_r4`, `${CLINVAR}MT[chr]+AND+3243[chrpos38]`])
  }
  const old = makeLinks({ ...SNV, ...mito, contig: 'MT', build: 'GRCh37' })
  expect(old.links.map(({ site }) => site)).toEqual(['ClinVar'])
  expect(old.notes[0]).toContain('no mitochondrial variants for GRCh37')
  expect(makeLinks({ ...SNV, ...mito, contig: 'chrM', build: 'GRCh37' }).links).toEqual([])
})

test('contigs', () => {
  expect(['chr1', '22', 'chrX', 'y', 'chrM', 'MT', '23', 'GL000191.1', 'chrUn_1'].map(chromosomeOf)).toEqual(
    ['1', '22', 'X', 'Y', 'M', 'M', null, null, null])
  expect(makeLinks({ ...SNV, contig: 'GL000191.1' }).notes[0]).toContain('GL000191.1')
})

test('protein accessions and gene ids', () => {
  expect(urls({ proteinAccession: 'P04637-2' }).at(-1)).toBe('https://www.uniprot.org/uniprotkb/P04637/entry')
  expect(urls({ gene: 'ENSG00000141510.12' }).slice(2)).toEqual([
    `${GNOMAD}/gene/ENSG00000141510?dataset=gnomad_r4`,
    'https://www.uniprot.org/uniprotkb?query=(ENSG00000141510)+AND+(organism_id:9606)'])
})

test('names cannot break out of the address', () => {
  for (const { url } of makeLinks({ ...SNV, gene: 'A/../?x=1&"#', proteinAccession: '../a?b' }).links) {
    expect(new URL(url).hash).toBe('')
    expect(url).not.toContain('..%2F..')
    expect([...new URL(url).searchParams.keys()].every((name) => ['dataset', 'term', 'query'].includes(name))).toBe(true)
  }
})
