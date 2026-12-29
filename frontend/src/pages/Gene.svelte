<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, isAbort, type ApiClient, type BusyNotice, type GeneModel, type IndexDetails, type Row, type Value,
           type VariantDetails, type VariantGene } from '../lib/api'
  import { buildLabel, FLAVOR_LABELS, STATE_NOTES } from '../lib/datasets'
  import { changesProtein, consequenceText, summarize } from '../lib/details/describe'
  import { makeLinks } from '../lib/details/links'
  import { NO_FILTERS } from '../lib/filters/filters'
  import { formatInteger, truncate } from '../lib/format'
  import { affectedBases, isInside, placeOf, placeText, type GeneVariant } from '../lib/gene/geneLayout'
  import GeneTrack from '../lib/gene/GeneTrack.svelte'
  import Term from '../lib/guidance/Term.svelte'
  import { formatRoute, variantsRoute, type GeneRoute, type Router, type VariantsRoute } from '../lib/router'

  let { api, router, route }: { api: ApiClient; router: Router; route: GeneRoute } = $props()

  /** the most that the server gives at a time */
  const PAGE_ROWS = 500
  const MAX_VARIANTS = 5000
  const MAX_LISTED = 200
  const LONGEST_ALLELE = 20
  const DOWNLOADS = {
    GRCh38: { file: 'MANE.GRCh38.v1.5.ensembl_genomic.gff.gz',
              site: 'MANE (www.ncbi.nlm.nih.gov/refseq/MANE) or Ensembl (www.ensembl.org)' },
    GRCh37: { file: 'Homo_sapiens.GRCh37.87.chr.gff3.gz', site: 'Ensembl for GRCh37 (grch37.ensembl.org)' },
  }

  interface ListedVariant extends GeneVariant {
    consequence: string | null
    place: string
  }

  /** the page is made anew for each navigation, so only the first value counts */
  // svelte-ignore state_referenced_locally
  const wanted: GeneRoute = route
  let title = $state(wanted.dataset)
  let file = $state.raw<IndexDetails | null>(null)
  let details = $state.raw<VariantDetails | null>(null)
  let answer = $state.raw<VariantGene | null>(null)
  let others = $state.raw<ListedVariant[]>([])
  /** of all variants in the region, as counted by the server */
  let total = $state(0)
  let areOthersLoaded = $state(false)
  let error = $state<string | null>(null)
  let othersError = $state<string | null>(null)
  let busy = $state.raw<BusyNotice | null>(null)
  const request = new AbortController()
  const options = { signal: request.signal, onBusy: (notice: BusyNotice) => (busy = notice) }

  const variant = $derived(details?.variant ?? null)
  const gene = $derived(answer?.gene ?? null)
  const name = $derived(text(variant?.gene) ?? gene?.symbol ?? text(variant?.transcript))
  const chosen = $derived(variant && toVariant(Number(variant.id), String(variant.contig), variant))
  const place = $derived(gene && chosen ? placeText(placeOf(gene, chosen.affected)) : null)
  const proteinLinks = $derived(variant && file ? makeLinks({
    build: file.build, contig: String(variant.contig), pos: Number(variant.pos), ref: String(variant.ref),
    alt: String(variant.alt), gene: text(variant.gene), proteinAccession: text(variant.protein_accession),
  }).links.filter(({ site }) => site === 'UniProt') : [])
  const back = $derived(tableRoute())

  $effect(() => {
    document.title = `${name ? `Gene ${name}` : 'Gene'} - ${title} - Variant UI`
  })

  function text(value: Value | undefined): string | null {
    return value === null || value === undefined || value === '' ? null : String(value)
  }

  function toVariant(id: number, contig: string, fields: Record<string, Value>): GeneVariant {
    const [ref, alt, pos] = [String(fields.ref), String(fields.alt), Number(fields.pos)]
    return { id, name: `${contig}:${formatInteger(pos)} ${truncate(ref, LONGEST_ALLELE)}>${truncate(alt, LONGEST_ALLELE)}`,
             impact: text(fields.impact), affected: affectedBases(pos, ref, alt) }
  }

  /** The table as it was left, or else, after a shared link, the whole file at this variant. */
  function tableRoute(): VariantsRoute {
    const { origin } = router
    if (origin?.page === 'variants' && origin.dataset === wanted.dataset) return origin
    // without filters and sorting, the ids are the numbers of the rows
    return { ...variantsRoute(wanted.dataset, wanted.flavor), filters: { ...NO_FILTERS }, row: wanted.variant - 1,
             variant: wanted.variant }
  }

  function transcriptName({ transcript, transcript_version: version }: GeneModel): string {
    return version === null ? transcript : `${transcript}.${version}`
  }

  async function loadOthers(model: GeneModel, contig: string, maxLength: number, fingerprint: string): Promise<void> {
    othersError = null
    others = []
    // the region goes by the position in the file, which for a deletion is before its first missing base
    const region = `${contig}:${Math.max(1, model.start - maxLength - 1)}-${model.end}`
    try {
      for (let offset = 0; offset < MAX_VARIANTS; offset += PAGE_ROWS) {
        const page = await api.rows(wanted.dataset, wanted.flavor, { region, sort: 'position', offset, limit: PAGE_ROWS }, options)
        if (page.fingerprint !== fingerprint) throw new Error('This dataset has just been updated on the server.')
        const found = page.rows.map((row: Row) => {
          const fields = Object.fromEntries(page.columns.map((column, index) => [column, row[index]!]))
          const item = toVariant(Number(fields.id), contig, fields)
          return { ...item, consequence: text(fields.consequence), place: placeText(placeOf(model, item.affected)) }
        })
        others = [...others, ...found.filter(({ id, affected }) => id !== wanted.variant && isInside(model, affected))]
        total = page.total
        if (offset + PAGE_ROWS >= page.total) break
      }
      areOthersLoaded = true
    } catch (problem) {
      if (!isAbort(problem)) othersError = errorText(problem)
    }
    busy = null
  }

  async function load(): Promise<void> {
    error = null
    const { dataset, flavor, variant: id } = wanted
    try {
      const [found, foundVariant, foundGene, list] = await Promise.all([
        api.details(dataset, flavor, options), api.variant(dataset, flavor, id, options),
        api.gene(dataset, flavor, id, options), api.datasets(options)])
      if (foundVariant.fingerprint !== found.fingerprint || foundGene.fingerprint !== found.fingerprint) {
        error = 'This dataset has just been updated on the server.'
        return
      }
      title = list.datasets.find(({ base }) => base === dataset)?.title ?? dataset
      file = found
      details = foundVariant
      answer = foundGene
      busy = null
      if (foundGene.gene) {
        await loadOthers(foundGene.gene, String(foundVariant.variant.contig), found.max_variant_length, found.fingerprint)
      }
    } catch (problem) {
      if (!isAbort(problem)) error = errorText(problem)
    }
    busy = null
  }

  onMount(() => {
    void load()
    return () => request.abort()
  })
</script>

{#snippet fact(label: string, value: string)}
  <div><dt>{label}</dt><dd>{value}</dd></div>
{/snippet}

<div class="page gene">
  <p><a href={formatRoute(back)} onclick={(event) => router.follow(event, back)}>← Back to the table</a></p>
  <h1>{name ? `Gene ${name}` : 'Gene'}</h1>
  <p class="badges">
    <span class="badge">{title}</span>
    {#if file}
      <span class="badge"><Term id={file.build === 'unknown' ? 'build_unknown' : 'build'}>{buildLabel(file.build)}</Term></span>
    {/if}
    <span class="badge"><Term id="file">File</Term>: {FLAVOR_LABELS[wanted.flavor]}</span>
  </p>
  {#if file?.is_stale}<p class="warning"><strong>Warning:</strong> {STATE_NOTES.stale}</p>{/if}
  {#if error}
    <p class="notice error" role="alert">{error} <button type="button" onclick={() => void load()}>Try again</button></p>
  {:else if !variant || !answer}
    <p role="status">{busy ? `${busy.detail} Trying again soon.` : 'Loading…'}</p>
  {:else}
    <p data-testid="summary">{summarize(variant)}</p>
    {#if gene && chosen && place}
      <p data-testid="place"><strong>This variant lies {place}.</strong></p>
      <GeneTrack {gene} {chosen} {others} description="Transcript {transcriptName(gene)}. The variant lies {place}. {
        formatInteger(others.length)} other variants of this file are shown." />
      <p class="muted" role="status" data-testid="others">
        {#if othersError}
          The other variants could not be loaded. {othersError}
        {:else if !areOthersLoaded}
          {busy ? `${busy.detail} Trying again soon.` : 'Loading the other variants…'}
        {:else if others.length === 0}
          This file has no other variants in this transcript.
        {:else}
          Other variants of this file in this transcript, in any sample and without the filters of the table:
          {formatInteger(others.length)}.
          {#if total > MAX_VARIANTS}
            These are only those with the lowest positions. There are more, which are not shown.
          {/if}
        {/if}
      </p>
      {#if others.length > 0}
        <details>
          <summary>List of the other variants</summary>
          <table class="gene-list">
            <thead><tr><th scope="col">Variant</th><th scope="col">Impact</th><th scope="col">Consequence</th>
              <th scope="col">Lies</th></tr></thead>
            <tbody>
              {#each others.slice(0, MAX_LISTED) as other (other.id)}
                <tr><td>{other.name}</td><td>{other.impact ?? '–'}</td>
                  <td>{other.consequence ? consequenceText(other.consequence) : '–'}</td><td>{other.place}</td></tr>
              {/each}
            </tbody>
          </table>
          {#if others.length > MAX_LISTED}<p class="muted">Only the first {MAX_LISTED} are listed.</p>{/if}
        </details>
      {/if}

      <h2><Term id="transcript_version">The transcript in the picture</Term></h2>
      <dl>
        {@render fact('Transcript', `${transcriptName(gene)}${gene.is_mane_select ? ' (MANE Select)' : ''}`)}
        {@render fact('Gene', gene.symbol ? `${gene.symbol} (${gene.accession})` : gene.accession)}
        {@render fact('Kind of gene', (gene.biotype ?? 'not known').replaceAll('_', ' '))}
        {@render fact('Place', `${variant.contig}:${formatInteger(gene.start)}-${formatInteger(gene.end)}`)}
        <div><dt><Term id="strand" /></dt>
          <dd>{gene.strand === '+' ? 'forward (+), read from left to right' : 'reverse (−), read from right to left'}</dd></div>
        {@render fact('Exons', formatInteger(gene.exons.length))}
        {@render fact('Source', answer.source ?? '')}
      </dl>
      <div data-testid="match">
        {#if gene.match === 'other_version'}
          <p class="notice warning">The file describes the variant by another version of this transcript, {variant.transcript}. The
            ends of the exons may differ.</p>
        {:else if gene.match === 'gene_only'}
          <p class="notice warning">{#if variant.transcript}The file describes the variant by the transcript {variant.transcript},
            which the gene models of this server do not have.{:else}The file does not name a transcript.{/if} Another transcript of
            the gene is shown, so the consequence given in the file may not fit the picture.</p>
        {:else if gene.match === 'unknown_version' && gene.transcript_version !== null}
          <p class="muted">The file does not say which version of the transcript it means.</p>
        {/if}
      </div>

      {#if changesProtein(variant)}
        <section aria-label="Protein structure">
          <h2>Protein structure</h2>
          <p>This variant is predicted to change the protein. A view of the protein structure is planned, but not available yet.</p>
          <ul>
            {#each proteinLinks as { label, url } (url)}
              <li><a href={url} target="_blank" rel="noopener noreferrer">{label}</a></li>
            {/each}
          </ul>
        </section>
      {/if}
    {:else}
      <div class="notice" data-testid="no-gene">
        {#if answer.state === 'no_gene'}
          <p>This file names no gene for this variant, so there is nothing to draw.</p>
        {:else if answer.state === 'unknown_build'}
          <p>The genome build of this file is unknown, so the gene cannot be drawn: the positions could be wrong.</p>
        {:else if answer.state === 'other_sequence'}
          <p>In GRCh37 files, chrM is often an older mitochondrial sequence with other positions than those of the genes, so the
            gene is not drawn.</p>
        {:else if answer.state === 'not_found'}
          <p>The gene models of this server ({answer.source}) have neither the transcript nor the gene of this variant on
            {variant.contig}. The gene may have another name there.</p>
        {:else}
          <p>{answer.state === 'missing' ? `This server has no gene models for ${answer.build}` :
            `The gene models for ${answer.build} are damaged, or were made by another version of this program`}, so it does not
            know where the exons are.</p>
          {#if answer.build !== 'unknown'}
            {const download = $derived(DOWNLOADS[answer.build])}
            <p><strong>For instructors:</strong> download an annotation file in GFF3 format from {download.site}, and run this
              command on the server. The server does not have to be restarted.</p>
            <pre>variant-ui genes --build {answer.build} {download.file}</pre>
          {/if}
        {/if}
      </div>
    {/if}
  {/if}
</div>
