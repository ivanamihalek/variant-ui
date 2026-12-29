<script lang="ts">
  import { errorText, isAbort, type ApiClient, type BusyNotice, type IndexDetails, type Value,
           type VariantDetails } from '../api'
  import { formatFloat, formatInteger } from '../format'
  import { TYPE_LABELS, type VariantType } from '../filters/filters'
  import type { TermId } from '../guidance/glossary'
  import Term from '../guidance/Term.svelte'
  import { consequenceText, summarize, zygosity } from './describe'
  import { makeLinks } from './links'

  interface Props {
    api: ApiClient
    file: IndexDetails
    id: number
    /** those for which the table can show a phase set */
    samples: string[]
    onClose: () => void
    onPhaseSet: (sample: string, contig: string, phaseSet: string) => void
    /** The ids are no longer those of the table. */
    onRebuilt: () => void
    geneHref: (id: number) => string
    onGene: (event: MouseEvent, id: number) => void
  }
  let { api, file, id, samples, onClose, onPhaseSet, onRebuilt, geneHref, onGene }: Props = $props()

  /** So that holding down an arrow key does not send a request for every row. */
  const DELAY_MS = 120

  let found = $state.raw<VariantDetails | null>(null)
  let error = $state<string | null>(null)
  let busy = $state.raw<BusyNotice | null>(null)
  let attempt = $state(0)

  const isLoading = $derived(error === null && found?.variant.id !== id)
  const variant = $derived(found?.variant ?? null)
  const calls = $derived([...(found?.calls ?? [])].sort((a, b) => Number(a.role === 'normal') - Number(b.role === 'normal')))
  const phased = $derived(calls.filter((call) => call.phase_set !== null || call.haplotype !== null))
  const external = $derived(variant && makeLinks({
    build: file.build, contig: String(variant.contig), pos: Number(variant.pos), ref: String(variant.ref),
    alt: String(variant.alt), gene: text(variant.gene), proteinAccession: text(variant.protein_accession) }))

  async function load(wanted: number, signal: AbortSignal): Promise<void> {
    error = null
    try {
      const result = await api.variant(file.base, file.flavor, wanted, { signal, onBusy: (notice) => (busy = notice) })
      if (signal.aborted) return
      if (result.fingerprint === file.fingerprint) found = result
      else onRebuilt()
    } catch (problem) {
      if (!isAbort(problem) && !signal.aborted) error = errorText(problem)
    }
    busy = null
  }

  $effect(() => {
    void attempt
    const wanted = id
    const request = new AbortController()
    // the first one at once
    const timer = setTimeout(() => void load(wanted, request.signal), found ? DELAY_MS : 0)
    return () => {
      clearTimeout(timer)
      request.abort()
    }
  })

  function text(value: Value | undefined): string | null {
    return value === null || value === undefined || value === '' ? null : String(value)
  }

  function integer(value: Value | undefined): string | null {
    return typeof value === 'number' ? formatInteger(value) : text(value)
  }

  function float(value: Value | undefined): string | null {
    return typeof value === 'number' ? formatFloat(value) : text(value)
  }

  /** Reads with the reference allele, and with the variant. */
  function reads(call: Record<string, Value>): string | null {
    const parts = [integer(call.ref_depth), integer(call.alt_depth)]
    return parts.every((part) => part === null) ? null : parts.map((part) => part ?? '?').join(' / ')
  }
</script>

{#snippet item(term: TermId, value: string | null)}
  <div>
    <dt><Term id={term} /></dt>
    <dd>{#if value === null}<span class="muted">not in this file</span>{:else}{value}{/if}</dd>
  </div>
{/snippet}

{#snippet callRow(term: TermId, value: (call: Record<string, Value>) => string | null)}
  <tr>
    <th scope="row"><Term id={term} /></th>
    {#each calls as call (call.sample)}<td>{value(call) ?? '–'}</td>{/each}
  </tr>
{/snippet}

<section class="details" aria-label="Details of the selected variant" aria-busy={isLoading}>
  <div class="details-top">
    <h2>{variant ? `${variant.contig}:${formatInteger(Number(variant.pos))}` : 'Variant'}</h2>
    <button type="button" onclick={onClose}>Close</button>
  </div>
  {#if error}
    <p class="notice error" role="alert">{error} <button type="button" onclick={() => attempt++}>Try again</button></p>
  {:else if busy}
    <p class="muted" role="status">{busy.detail} Trying again soon.</p>
  {:else if !variant}
    <p class="muted" role="status">Loading…</p>
  {/if}
  {#if variant}
    <div class={['details-body', { loading: isLoading || error }]}>
      <p data-testid="summary">{summarize(variant)}</p>

      <h3><Term id="gene">Gene and transcript</Term></h3>
      <dl>
        {@render item('change', `${variant.ref}>${variant.alt}`)}
        {@render item('gene', text(variant.gene))}
        {@render item('transcript', text(variant.transcript))}
        {@render item('cds_change', text(variant.cds_change))}
        {@render item('protein_change', text(variant.protein_change))}
        {@render item('protein_accession', text(variant.protein_accession))}
      </dl>
      {#if variant.gene !== null || variant.transcript !== null}
        <p><a href={geneHref(Number(variant.id))} onclick={(event) => onGene(event, Number(variant.id))}>
          Show where it falls in the gene</a></p>
      {/if}

      <h3><Term id="consequence" /></h3>
      <dl>
        {@render item('variant_type', TYPE_LABELS[variant.type as VariantType] ?? text(variant.type))}
        {@render item('consequence', variant.consequence === null ? null : consequenceText(String(variant.consequence)))}
        {@render item('impact', text(variant.impact))}
      </dl>

      <h3><Term id="evidence" /></h3>
      <dl>
        {@render item('quality', float(variant.qual))}
        {@render item('filter', text(variant.filter))}
      </dl>
      {#if calls.length > 0}
        <table class="calls">
          <thead>
            <tr>
              <th scope="col"><Term id="calls_per_sample" /></th>
              {#each calls as call (call.sample)}
                <th scope="col">{call.sample}{#if call.role === 'tumor' || call.role === 'normal'}<br>
                  <Term id="sample_role">{call.role}</Term>{/if}</th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {@render callRow('genotype', (call) => text(call.genotype))}
            {@render callRow('zygosity', (call) => zygosity(call.genotype ?? null) || null)}
            {@render callRow('genotype_quality', (call) => float(call.genotype_quality))}
            {@render callRow('depth', (call) => integer(call.depth))}
            {@render callRow('ref_alt_depth', reads)}
            {@render callRow('vaf', (call) => float(call.vaf))}
          </tbody>
        </table>
      {:else}
        <p class="muted">This file has no samples, so there is no depth, genotype or VAF.</p>
      {/if}

      <h3><Term id="population_frequency" /></h3>
      <dl>
        {@render item('gnomad_af', float(variant.gnomad_af))}
        {@render item('gnomad_hom', integer(variant.gnomad_hom))}
      </dl>
      {#if variant.gnomad_af === null}
        <p class="muted">Without a frequency, the variant may be very rare, or it was not looked up. It does not mean that
          the variant causes disease.</p>
      {/if}

      <h3><Term id="phasing" /></h3>
      {#each phased as call (call.sample)}
        {const phaseSet = $derived(text(call.phase_set))}
        <dl>
          {#if calls.length > 1}{@render item('sample', text(call.sample))}{/if}
          {@render item('phase_set', phaseSet)}
          {@render item('haplotype', text(call.haplotype))}
        </dl>
        {#if phaseSet !== null && samples.includes(String(call.sample))}
          <p><button type="button" onclick={() => onPhaseSet(String(call.sample), String(variant.contig), phaseSet)}>
            Show this phase set{calls.length > 1 ? ` in ${call.sample}` : ''}</button></p>
        {/if}
      {:else}
        <p class="muted">Not phased: it is not known which of the two DNA copies has this variant.</p>
      {/each}
      {#if phased.length > 0}
        <p class="muted">In the same phase set, <code>0|1</code> with <code>0|1</code> is on the same DNA copy
          (<em>cis</em>), and <code>0|1</code> with <code>1|0</code> on opposite copies (<em>trans</em>). The same phase set
          alone does not mean the same copy.</p>
      {/if}

      <h3><Term id="phenotypes" /></h3>
      {#if variant.phenotypes === null}
        <p class="muted">None in this file.</p>
      {:else}
        <ul>{#each String(variant.phenotypes).split('; ') as phenotype, i (i)}<li>{phenotype}</li>{/each}</ul>
      {/if}

      <h3><Term id="external_links" /></h3>
      <ul>
        {#each external?.links as { label, url } (url)}
          <li><a href={url} target="_blank" rel="noopener noreferrer">{label}</a></li>
        {/each}
      </ul>
      {#each external?.notes as note (note)}<p class="muted">{note}</p>{/each}
    </div>
  {/if}
</section>
