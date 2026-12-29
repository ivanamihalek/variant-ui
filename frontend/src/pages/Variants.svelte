<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, isAbort, type ApiClient, type BusyNotice, type DatasetSummary,
           type IndexDetails } from '../lib/api'
  import { ANALYSIS_LABELS, buildLabel, fileToOpen, FLAVOR_LABELS, STATE_NOTES } from '../lib/datasets'
  import { formatInteger, formatRowRange } from '../lib/format'
  import type { Router, VariantsRoute } from '../lib/router'
  import { chooseColumns } from '../lib/table/columns'
  import type { RowRange } from '../lib/table/scroll'
  import { nextSort, type SortColumn } from '../lib/table/sorting'
  import { TableView } from '../lib/table/tableView'
  import VariantTable from '../lib/table/VariantTable.svelte'

  let { api, router, route }: { api: ApiClient; router: Router; route: VariantsRoute } = $props()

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
  let rowText = $state('')
  let table: VariantTable | undefined = $state()
  let urlTimer: ReturnType<typeof setTimeout> | undefined
  const request = new AbortController()

  const title = $derived(dataset?.title ?? initial.dataset)
  const columns = $derived(chooseColumns(details?.columns_with_data ?? []))
  const total = $derived((void version, view?.total ?? 0))
  const isLoading = $derived((void version, view?.isLoading ?? true))
  const viewError = $derived((void version, view?.error ?? null))
  const viewBusy = $derived((void version, view?.busy ?? null))
  const sample = $derived(details && details.samples.length > 1 ? details.default_sample : null)

  $effect(() => {
    isSlow = false
    if (!isLoading) return
    const timer = setTimeout(() => (isSlow = true), SLOW_MS)
    return () => clearTimeout(timer)
  })

  $effect(() => {
    document.title = `${title} - Variant UI`
  })

  function updateUrl(change: Partial<VariantsRoute>): void {
    current = { ...current, ...change }
    clearTimeout(urlTimer)
    urlTimer = setTimeout(() => router.update(current), URL_DELAY_MS)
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
      initialRow = current.row
      view = new TableView({
        flavor,
        fingerprint: found.fingerprint,
        expectedTotal: found.row_count,
        sort: current.sort,
        row: current.row,
        fetchPage: ({ offset, limit, sort }, pageOptions) => {
          const order = sort ? { sort: sort.column, descending: sort.descending } : {}
          return api.rows(found.base, flavor, { offset, limit, ...order }, pageOptions)
        },
        onChange: () => version++,
        onRebuilt: () => {
          // the ids are those of the previous index
          selectedId = null
          updateUrl({ variant: null })
          wasRebuilt = true
          void load()
        },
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

<div class="variants">
  <div class="variants-top">
    <p><a href="/" onclick={(event) => router.follow(event, { page: 'datasets' })}>← All datasets</a></p>
    <h1>{title}</h1>
    {#if details}
      <p class="badges">
        <span class="badge">{buildLabel(details.build)}</span>
        <span class="badge">{ANALYSIS_LABELS[details.analysis]}</span>
        <span class="badge">File: {FLAVOR_LABELS[details.flavor]}</span>
        {#if sample}<span class="badge">Depth and phase: sample {sample}</span>{/if}
      </p>
    {/if}
  </div>
  {#if details?.is_stale}<p class="notice warning"><strong>Warning:</strong> {STATE_NOTES.stale}</p>{/if}
  {#if wasRebuilt}
    <p class="notice" role="status">
      This dataset has just been updated on the server, so the table was loaded again.
      <button type="button" onclick={() => (wasRebuilt = false)}>Close</button>
    </p>
  {/if}
  {#if error}
    <p class="notice error" role="alert">{error} <button type="button" onclick={() => void load()}>Try again</button></p>
  {:else if !view}
    <p class="variants-top" role="status">{busy ? `${busy.detail} Trying again soon.` : 'Opening the dataset…'}</p>
  {:else}
    <div class="toolbar">
      <span class="readout" data-testid="readout">{formatRowRange(visible.first, visible.last, total)}</span>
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
    {#if viewError}
      <p class="notice error" role="alert">
        {errorText(viewError)} <button type="button" onclick={() => view?.retry()}>Try again</button>
      </p>
    {/if}
    {#if total === 0 && !isLoading}
      <p class="notice">There are no variants to show in this file.</p>
    {/if}
    {#key view}
      <VariantTable bind:this={table} {view} {version} columns={columns.shown} label="Variants of {title}"
                    {initialRow} {selectedId} {onSort} {onSelect} {onVisible} />
    {/key}
    {#if columns.hidden.length > 0}
      <p class="table-note muted">
        Not shown, as this file has no data for them: {columns.hidden.map(({ label }) => label).join(', ')}.
      </p>
    {/if}
  {/if}
</div>
