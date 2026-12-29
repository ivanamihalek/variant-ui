<script lang="ts">
  import { onMount, tick, type Snippet } from 'svelte'
  import { ApiError, errorText, isAbort, type Analysis, type ApiClient, type BusyNotice, type DatasetSummary, type Flavor,
           type IndexDetails, type RowsQuery } from '../lib/api'
  import { ANALYSIS_LABELS, buildLabel, fileToOpen, FLAVOR_LABELS, STATE_NOTES } from '../lib/datasets'
  import { skippedText } from '../lib/details/describe'
  import DetailsPanel from '../lib/details/DetailsPanel.svelte'
  import FilterBar from '../lib/filters/FilterBar.svelte'
  import { chipsOf, filterProblem, isSameFilters, NO_FILTERS, toQuery, type Filters } from '../lib/filters/filters'
  import { formatInteger, formatRowRange } from '../lib/format'
  import Term from '../lib/guidance/Term.svelte'
  import { tip } from '../lib/guidance/tip.svelte'
  import { columnsWithData, defaultFilters, modeColumns, MODES, selectableSamples } from '../lib/modes'
  import PrioritizeButton from '../lib/PrioritizeButton.svelte'
  import { formatRoute, type GeneRoute, type Router, type VariantsRoute } from '../lib/router'
  import { chooseColumns } from '../lib/table/columns'
  import type { RowRange } from '../lib/table/scroll'
  import { nextSort, type SortColumn } from '../lib/table/sorting'
  import { TableView } from '../lib/table/tableView'
  import VariantTable from '../lib/table/VariantTable.svelte'

  interface Props {
    api: ApiClient
    router: Router
    route: VariantsRoute
    /** gives the content of the panel on the right, or null to close it */
    onPanel: (content: Snippet | null) => void
    /** gives the type of analysis when it is known, so that help opens at the right topic */
    onAnalysis: (analysis: Analysis | null) => void
  }
  let { api, router, route, onPanel, onAnalysis }: Props = $props()

  /** Longer waits get an explanation. */
  const SLOW_MS = 1000
  /** Browsers limit how often the URL may change. */
  const URL_DELAY_MS = 300

  /** the page is made anew for each navigation, so only the first value counts */
  // svelte-ignore state_referenced_locally
  const initial: VariantsRoute = route
  /** what the URL says, or will say in a moment */
  let current = initial
  let initialRow = $state(initial.row)
  let details = $state.raw<IndexDetails | null>(null)
  let dataset = $state.raw<DatasetSummary | null>(null)
  let view = $state.raw<TableView | null>(null)
  let version = $state(0)
  let error = $state<string | null>(null)
  let busy = $state.raw<BusyNotice | null>(null)
  let wasRebuilt = $state(false)
  let isSlow = $state(false)
  let visible: RowRange = $state.raw({ first: 0, last: -1 })
  let selectedId = $state(initial.variant)
  let filters = $state.raw<Filters>({ ...NO_FILTERS })
  /** null for the default one */
  let chosenSample = $state<string | null>(null)
  let areFiltersOpen = $state(false)
  let isSwitching = false
  /** the selected variant has no counterpart in the file that was switched to */
  let isSelectionLost = $state(false)
  /** the variant to scroll to when the rows are there */
  let sought = $state<number | null>(null)
  let rowText = $state('')
  let table: VariantTable | undefined = $state()
  let urlTimer: ReturnType<typeof setTimeout> | undefined
  const request = new AbortController()

  const title = $derived(dataset?.title ?? initial.dataset)
  const withData = $derived(details ? columnsWithData(details) : [])
  const columns = $derived(chooseColumns(details ? modeColumns(details) : [], withData))
  const total = $derived((void version, view?.total ?? 0))
  const isLoading = $derived((void version, view?.isLoading ?? true))
  const viewError = $derived((void version, view?.error ?? null))
  const hasRows = $derived((void version, (view?.revision ?? 0) > 0))
  const viewBusy = $derived((void version, view?.busy ?? null))
  const samples = $derived(details ? selectableSamples(details) : [])
  const sample = $derived(chosenSample ?? details?.default_sample ?? null)
  const isPanelOpen = $derived(details !== null && view !== null && selectedId !== null)
  const chips = $derived(chipsOf(filters))
  const skipped = $derived(details ? skippedText(details.skipped, details.max_variant_length) : '')
  const problem = $derived(viewError instanceof ApiError && viewError.status === 422
    ? filterProblem(viewError.message) : null)

  $effect(() => {
    isSlow = false
    if (!isLoading) return
    const timer = setTimeout(() => (isSlow = true), SLOW_MS)
    return () => clearTimeout(timer)
  })

  $effect(() => {
    document.title = `${title} - Variant UI`
  })

  $effect(() => {
    if (problem) areFiltersOpen = true
  })

  $effect(() => {
    onPanel(isPanelOpen ? panel : null)
    return () => onPanel(null)
  })

  $effect(() => {
    onAnalysis(details?.analysis ?? null)
    return () => onAnalysis(null)
  })

  $effect(() => {
    void version
    if (sought === null || !view || !table || view.revision === 0) return
    const index = view.indexOf(sought)
    sought = null
    if (index !== null) table.goToRow(index)
  })

  function updateUrl(change: Partial<VariantsRoute>): void {
    current = { ...current, ...change }
    clearTimeout(urlTimer)
    urlTimer = setTimeout(() => router.update(current), URL_DELAY_MS)
  }

  function onRebuilt(): void {
    // the ids are those of the previous index
    selectedId = null
    updateUrl({ variant: null })
    wasRebuilt = true
    void load()
  }

  /** The filters and the sample, as the API wants them. */
  function rowsQuery(): RowsQuery {
    return { ...toQuery(filters), ...(chosenSample === null ? {} : { sample: chosenSample }) }
  }

  async function load(): Promise<void> {
    error = null
    view?.dispose()
    view = null
    const options = { signal: request.signal, onBusy: (notice: BusyNotice) => (busy = notice) }
    try {
      const { datasets } = await api.datasets(options)
      dataset = datasets.find(({ base }) => base === current.dataset) ?? null
      const flavor = current.flavor ?? (dataset && (fileToOpen(dataset)?.flavor ?? dataset.preferred)) ?? 'raw'
      const found = await api.details(current.dataset, flavor, options)
      if (current.flavor !== flavor) updateUrl({ flavor })
      details = found
      filters = current.filters ?? defaultFilters(found)
      const isKnownSample = current.sample !== found.default_sample && selectableSamples(found).includes(current.sample ?? '')
      chosenSample = isKnownSample ? current.sample : null
      initialRow = current.row
      view = new TableView({
        flavor,
        fingerprint: found.fingerprint,
        expectedTotal: found.row_count,
        sort: current.sort,
        filters: rowsQuery(),
        row: current.row,
        fetchPage: ({ offset, limit, sort, filters: narrowing }, pageOptions) => {
          const order = sort ? { sort: sort.column, descending: sort.descending } : {}
          return api.rows(found.base, flavor, { offset, limit, ...order, ...narrowing }, pageOptions)
        },
        onChange: () => version++,
        onRebuilt,
      })
    } catch (problem) {
      if (!isAbort(problem)) error = errorText(problem)
    }
    busy = null
  }

  function onSort(column: SortColumn): void {
    if (!view) return
    const sort = nextSort(view.sort, column)
    view.setSort(sort)
    updateUrl({ sort })
  }

  function onSelect(id: number): void {
    selectedId = id
    updateUrl({ variant: id })
  }

  function onClosePanel(): void {
    selectedId = null
    updateUrl({ variant: null })
    table?.focus()
  }

  function showFiltered(next: Filters, nextSample: string | null = chosenSample): void {
    if (!view || !details) return
    filters = next
    chosenSample = nextSample === details.default_sample ? null : nextSample
    const isDefault = isSameFilters(next, defaultFilters(details))
    updateUrl({ filters: isDefault ? null : next, sample: chosenSample })
    view.setFilters(rowsQuery())
  }

  function onSample(event: Event): void {
    // names of phase sets are those of one sample
    const next = filters.phase_set === null ? filters : { ...filters, phase_set: null, region: null }
    showFiltered(next, (event.currentTarget as HTMLSelectElement).value)
  }

  /** All of the set, so without the other filters. */
  function onPhaseSet(phaseSample: string, contig: string, phaseSet: string): void {
    showFiltered({ ...NO_FILTERS, region: contig, phase_set: phaseSet }, phaseSample)
  }

  function geneRoute(id: number): GeneRoute {
    return { page: 'gene', dataset: initial.dataset, flavor: details!.flavor, variant: id }
  }

  function onGene(event: MouseEvent, id: number): void {
    // the way back leads to this address, so it must not wait for the timer
    clearTimeout(urlTimer)
    router.update(current)
    router.follow(event, geneRoute(id))
  }

  /** The id that the selected variant has in another file, which numbers them differently. */
  async function findIn(flavor: Flavor, id: number): Promise<number | null> {
    const options = { signal: request.signal }
    const { variant } = await api.variant(current.dataset, details!.flavor, id, options)
    const region = `${variant.contig}:${variant.pos}`
    const page = await api.rows(current.dataset, flavor, { region, limit: 500 }, options)
    const at = (name: string) => page.columns.indexOf(name)
    const row = page.rows.find((values) => ['contig', 'pos', 'ref', 'alt'].every((name) => values[at(name)] === variant[name]))
    return (row?.[at('id')] as number | undefined) ?? null
  }

  async function onSwitch(flavor: Flavor): Promise<void> {
    if (isSwitching) return
    isSwitching = true
    isSelectionLost = false
    let id: number | null = null
    if (selectedId !== null) {
      try {
        id = await findIn(flavor, selectedId)
      } catch (problem) {
        // the switch itself is more important than the selection
        if (isAbort(problem)) return
      }
      isSelectionLost = id === null
    }
    isSwitching = false
    selectedId = id
    sought = id
    updateUrl({ flavor, variant: id, row: 0 })
    await load()
    await tick()
    // the button was away for a moment, and with it the focus
    if (document.activeElement === document.body) table?.focus()
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Escape' || selectedId === null) return
    if ((event.target as Element).matches('input, select')) return
    onClosePanel()
  }

  function onVisible(rows: RowRange): void {
    visible = rows
    updateUrl({ row: rows.first })
  }

  function onGoToRow(event: SubmitEvent): void {
    event.preventDefault()
    const row = Number(rowText.replace(/[\s,]/g, ''))
    if (Number.isInteger(row) && row >= 1) table?.goToRow(row - 1)
  }

  onMount(() => {
    void load()
    return () => {
      request.abort()
      clearTimeout(urlTimer)
      view?.dispose()
    }
  })
</script>

<svelte:window onkeydown={onKeydown} />

{#snippet panel()}
  {#if details && selectedId !== null}
    <DetailsPanel {api} file={details} id={selectedId} {samples} onClose={onClosePanel} {onPhaseSet} {onRebuilt}
                  geneHref={(id) => formatRoute(geneRoute(id))} {onGene} />
  {/if}
{/snippet}

<div class="variants">
  <div class="variants-top">
    <p><a href="/" onclick={(event) => router.follow(event, { page: 'datasets' })}>← All datasets</a></p>
    <h1>{title}</h1>
    {#if details}
      <p class="badges">
        <span class="badge" data-tour="mode"><Term id={MODES[details.analysis].term}>{ANALYSIS_LABELS[details.analysis]}</Term></span>
        <span class="badge">
          <Term id={details.build === 'unknown' ? 'build_unknown' : 'build'}>{buildLabel(details.build)}</Term>
        </span>
        <span class="badge"><Term id="file">File</Term>: {FLAVOR_LABELS[details.flavor]}</span>
        {#if samples.length === 1 && details.samples.length > 1}
          <span class="badge"><Term id="sample" />: {sample}</span>
        {/if}
      </p>
      {#if details.analysis === 'somatic_tumor_only'}
        <p class="warning" data-testid="tumor-only">Without a normal sample, inherited (germline) variants cannot be fully
          excluded: some of these variants may not come from the tumor.</p>
      {/if}
    {/if}
  </div>
  {#if details?.is_stale}<p class="notice warning"><strong>Warning:</strong> {STATE_NOTES.stale}</p>{/if}
  {#if wasRebuilt}
    <p class="notice" role="status">
      This dataset has just been updated on the server, so the table was loaded again.
      <button type="button" onclick={() => (wasRebuilt = false)}>Close</button>
    </p>
  {/if}
  {#if isSelectionLost}
    <p class="notice" role="status">
      The selected variant was not found in this file.
      <button type="button" onclick={() => (isSelectionLost = false)}>Close</button>
    </p>
  {/if}
  {#if error}
    <p class="notice error" role="alert">{error} <button type="button" onclick={() => void load()}>Try again</button></p>
  {:else if !view}
    <p class="variants-top" role="status">{busy ? `${busy.detail} Trying again soon.` : 'Opening the dataset…'}</p>
  {:else}
    <div class="toolbar">
      {#if dataset && details}<PrioritizeButton {dataset} shown={details.flavor} {onSwitch} />{/if}
      <button type="button" aria-expanded={areFiltersOpen} data-tour="filters"
              onclick={() => (areFiltersOpen = !areFiltersOpen)}>Filters {areFiltersOpen ? '▴' : '▾'}</button>
      {#if samples.length > 1}
        <label {@attach tip('sample')}>
          <span class="hinted">Sample</span>
          <select value={sample} onchange={onSample}>
            {#each samples as name (name)}<option value={name}>{name}</option>{/each}
          </select>
        </label>
      {/if}
      <span class="readout" data-testid="readout" data-tour="readout">{formatRowRange(visible.first, visible.last, total)}</span>
      <form onsubmit={onGoToRow}>
        <label>Go to row <input type="text" inputmode="numeric" size="10" placeholder={`1-${formatInteger(total)}`}
                                bind:value={rowText}></label>
        <button type="submit">Go</button>
      </form>
      <span class="muted" role="status">
        {#if viewBusy}
          {viewBusy.detail} Trying again soon (attempt {viewBusy.attempt + 1}).
        {:else if isLoading}
          {isSlow ? 'The server is still working. For a large file this can take several seconds.' : 'Loading…'}
        {/if}
      </span>
    </div>
    {#if areFiltersOpen}
      <FilterBar {filters} columnsWithData={withData} {problem} onChange={(next) => showFiltered(next)} />
    {/if}
    {#if chips.length > 0}
      <div class="chips">
        {#each chips as chip (chip.name)}
          <span class="chip">{chip.label}
            <button type="button" aria-label="Remove the filter: {chip.label}"
                    onclick={() => showFiltered(chip.without)}>×</button></span>
        {/each}
        <button type="button" onclick={() => showFiltered({ ...NO_FILTERS })}>Clear all filters</button>
        <span data-testid="matching">
          {#if isLoading}Counting the matching variants…{:else if !viewError}
            {formatInteger(total)} of {formatInteger(details?.row_count ?? 0)} <Term id="matching">variants match</Term>
          {/if}
        </span>
      </div>
    {/if}
    {#if problem}
      <p class="notice error" role="alert">
        {hasRows ? 'The filter was not applied, and the table is still the previous one.' : 'The filter cannot be applied.'}
        {problem.text}
      </p>
    {:else if viewError}
      <p class="notice error" role="alert">
        {errorText(viewError)} <button type="button" onclick={() => view?.retry()}>Try again</button>
      </p>
    {/if}
    {#if total === 0 && !isLoading && !viewError}
      <p class="notice" role="status" data-testid="empty">
        {#if chips.length > 0}
          No variant matches all of these filters: {chips.map(({ label }) => label).join('; ')}.
          <button type="button" onclick={() => showFiltered({ ...NO_FILTERS })}>Clear the filters</button>
        {:else}
          There are no variants to show in this file.
        {/if}
      </p>
    {/if}
    {#key view}
      <VariantTable bind:this={table} {view} {version} columns={columns.shown} label="Variants of {title}"
                    {initialRow} {selectedId} {onSort} {onSelect} {onVisible} />
    {/key}
    {#if skipped}
      <p class="table-note" data-testid="skipped">
        <Term id="skipped">Not in this table</Term>, which shows only small variants: {skipped}.
      </p>
    {/if}
    {#if columns.hidden.length > 0}
      <p class="table-note muted">
        Not shown, as this file has no data for them: {columns.hidden.map(({ label }) => label).join(', ')}.
      </p>
    {/if}
  {/if}
</div>
