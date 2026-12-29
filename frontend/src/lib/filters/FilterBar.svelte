<script lang="ts">
  import { onDestroy, untrack } from 'svelte'
  import { formatFloat } from '../format'
  import type { TermId } from '../guidance/glossary'
  import { tip } from '../guidance/tip.svelte'
  import { AF_STEPS, draftOf, FilterSender, IMPACTS, isSameFilters, readDraft, TYPE_LABELS, TYPES, VAF_STEP,
           type FilterName, type Filters } from './filters'

  interface Props {
    /** those in use */
    filters: Filters
    /** API columns that have values in this file */
    columnsWithData: readonly string[]
    /** what the server said about one of the filters */
    problem: { name: FilterName; text: string } | null
    onChange: (filters: Filters) => void
  }
  let { filters, columnsWithData, problem, onChange }: Props = $props()

  /** The API column that each filter needs. The others are always there. */
  const NEEDS: Partial<Record<FilterName, string>> = {
    gene: 'gene', impact: 'impact', pass_only: 'filter', min_depth: 'depth', min_quality: 'qual', min_vaf: 'vaf',
    max_gnomad_af: 'gnomad_af',
  }

  // svelte-ignore state_referenced_locally
  let draft = $state(draftOf(filters))
  // svelte-ignore state_referenced_locally
  const sender = new FilterSender(filters, (next) => onChange(next))
  const reading = $derived(readDraft(draft))
  const isFrequencyUnusual = $derived(draft.max_gnomad_af !== null && !AF_STEPS.includes(draft.max_gnomad_af))

  $effect(() => {
    // changed elsewhere, for example with a chip
    const next = filters
    untrack(() => {
      if (isSameFilters(next, sender.sent)) return
      sender.reset(next)
      draft = draftOf(next)
    })
  })

  $effect(() => sender.propose(reading.filters))

  onDestroy(() => sender.dispose())

  function isOffered(name: FilterName): boolean {
    const column = NEEDS[name]
    return column === undefined || columnsWithData.includes(column) || String(filters[name] || '') !== ''
  }

  function problemOf(name: FilterName): string | null {
    return reading.problems[name] ?? (problem?.name === name ? problem.text : null)
  }
</script>

{#snippet message(name: FilterName)}
  {const text = $derived(problemOf(name))}
  {#if text}<span class="field-problem" id="problem-{name}" role="status">{text}</span>{/if}
{/snippet}

{#snippet textField(name: 'gene' | 'region' | 'min_depth' | 'min_quality', label: string, term: TermId, size: number,
                    placeholder: string)}
  <div class="field">
    <label {@attach tip(term)}>
      <span class="hinted">{label}</span>
      <input type="text" {size} {placeholder} maxlength={name === 'gene' ? 100 : 200} spellcheck="false"
             autocomplete="off" inputmode={name.startsWith('min_') ? 'numeric' : 'text'}
             aria-invalid={problemOf(name) !== null} aria-errormessage="problem-{name}" bind:value={draft[name]}
             oninput={() => { if (name === 'region') draft.phase_set = null }}>
    </label>
    {@render message(name)}
  </div>
{/snippet}

<div class="filter-bar" role="group" aria-label="Filters">
  {#if isOffered('gene')}{@render textField('gene', 'Gene', 'filter_gene', 10, 'BRCA1')}{/if}
  {@render textField('region', 'Region', 'filter_region', 26, 'chr7:55000000-55200000')}
  {#if isOffered('impact')}
    <fieldset class="field" {@attach tip('filter_impact')}>
      <legend class="hinted">Impact</legend>
      {#each IMPACTS as impact (impact)}
        <label><input type="checkbox" value={impact} bind:group={draft.impact}> {impact}</label>
      {/each}
      {@render message('impact')}
    </fieldset>
  {/if}
  <fieldset class="field" {@attach tip('filter_type')}>
    <legend class="hinted">Type</legend>
    {#each TYPES as type (type)}
      <label><input type="checkbox" value={type} bind:group={draft.type}> {TYPE_LABELS[type]}</label>
    {/each}
    {@render message('type')}
  </fieldset>
  {#if isOffered('pass_only')}
    <div class="field">
      <label {@attach tip('filter_pass')}>
        <input type="checkbox" bind:checked={draft.pass_only}> <span class="hinted">PASS only</span>
      </label>
    </div>
  {/if}
  {#if isOffered('min_depth')}{@render textField('min_depth', 'Minimum depth', 'filter_depth', 5, '20')}{/if}
  {#if isOffered('min_quality')}{@render textField('min_quality', 'Minimum quality', 'filter_quality', 5, '30')}{/if}
  {#if isOffered('min_vaf')}
    <div class="field">
      <label {@attach tip('filter_vaf')}>
        <span class="hinted">Minimum VAF</span>
        <input type="range" min="0" max="1" step={VAF_STEP} aria-valuetext={draft.min_vaf === null ? 'any' : undefined}
               bind:value={() => draft.min_vaf ?? 0, (value) => (draft.min_vaf = value || null)}>
        <output>{draft.min_vaf === null ? 'any' : formatFloat(draft.min_vaf)}</output>
      </label>
      {@render message('min_vaf')}
    </div>
  {/if}
  {#if isOffered('max_gnomad_af')}
    <div class="field">
      <label {@attach tip('filter_gnomad')}>
        <span class="hinted">Maximum gnomAD frequency</span>
        <select bind:value={draft.max_gnomad_af}>
          <option value={null}>any</option>
          {#if isFrequencyUnusual}<option value={draft.max_gnomad_af}>{formatFloat(draft.max_gnomad_af!)}</option>{/if}
          {#each AF_STEPS as step (step)}<option value={step}>{formatFloat(step)}</option>{/each}
        </select>
      </label>
      <label {@attach tip('filter_missing_af')}>
        <input type="checkbox" disabled={draft.max_gnomad_af === null} bind:checked={draft.include_missing_af}>
        <span class="hinted">keep variants without a frequency</span>
      </label>
      {@render message('max_gnomad_af')}
    </div>
  {/if}
</div>
