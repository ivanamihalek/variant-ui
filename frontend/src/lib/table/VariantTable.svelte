<script lang="ts">
  import { onMount, untrack } from 'svelte'
  import type { Row } from '../api'
  import { tip } from '../guidance/tip.svelte'
  import Term from '../guidance/Term.svelte'
  import { FrameMeter } from './adaptive'
  import { makeGetter, type Column } from './columns'
  import { ROW_HEIGHT, ScrollMap, type RowRange } from './scroll'
  import type { Sort, SortColumn } from './sorting'
  import type { TableView } from './tableView'

  interface Props {
    view: TableView
    /** increases with every change in `view`, which does not notify Svelte by itself */
    version: number
    columns: Column[]
    label: string
    initialRow: number
    selectedId: number | null
    onSort: (column: SortColumn) => void
    onSelect: (id: number) => void
    onVisible: (rows: RowRange) => void
  }
  let { view, version, columns, label, initialRow, selectedId, onSort, onSelect, onVisible }: Props = $props()

  /** All rows are placed relative to a row near the visible ones, as browsers are not exact with huge offsets. */
  const ANCHOR_STEP = 1000
  const HEADER_HEIGHT = 32
  const IDLE_MS = 150
  /** Wheel steps from here on, in pixels, come from a mouse with notches and not from a trackpad. */
  const NOTCH = 60
  const GLIDE = 0.3

  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
  const meter = new FrameMeter(() => reducedMotion.matches)

  let scroller: HTMLDivElement
  let boxHeight = $state(0)
  let settings = $state.raw(meter.settings)
  /** exact position in pixels, see scroll.ts */
  let top = $state(0)
  /** the row that the keyboard moves */
  let active = $state<number | null>(null)

  // not reactive: used only between events and frames
  let domTop = 0
  let isDomMoved = false
  let glideTo: number | null = null
  let frameRequest = 0
  let lastMoved = 0
  let isPlaced = false
  /** the row to select as soon as it is loaded */
  let awaited: number | null = null

  const total = $derived((void version, view.total))
  const sort: Sort | null = $derived((void version, view.sort))
  const isLoading = $derived((void version, view.isLoading))
  const revision = $derived((void version, view.revision))
  const map = $derived(new ScrollMap(total, Math.max(0, boxHeight - HEADER_HEIGHT)))
  const visible = $derived(map.visibleRows(top))
  const firstVisible = $derived(visible.first)
  const lastVisible = $derived(visible.last)

  const poolSize = $derived(Math.min(total, map.rowsPerPage + 2 + 2 * settings.margin))
  const start = $derived(Math.max(0, Math.min(firstVisible - settings.margin, total - poolSize)))
  const anchor = $derived(Math.floor(start / ANCHOR_STEP) * ANCHOR_STEP)
  /** Each element keeps its place in this list, and takes the next row when its own one has left the pool. */
  const indexes = $derived(Array.from({ length: poolSize }, (_, slot) => {
    const offset = (slot - start) % poolSize
    return start + (offset < 0 ? offset + poolSize : offset)
  }))

  const positions = $derived.by(() => {
    void version
    return new Map(view.columns.map((name, position) => [name, position]))
  })
  const idPosition = $derived(positions.get('id') ?? 0)
  /** The remaining space goes to a text in the last column. Numbers would end up far from the others. */
  const grid = $derived(columns.map(({ width, isNumeric }, i) => {
    return i < columns.length - 1 || isNumeric ? `${width}px` : `minmax(${width}px, 1fr)`
  }).join(' '))
  const width = $derived(columns.reduce((sum, column) => sum + column.width, 0))
  const activeId = $derived(active !== null && indexes.includes(active) ? `row-${active}` : undefined)

  function rowAt(index: number, _version: number): Row | undefined {
    return view.row(index)
  }

  function ariaSort(column: Column): 'ascending' | 'descending' | 'none' | undefined {
    if (!column.sort) return undefined
    if (sort?.column !== column.sort) return 'none'
    return sort.descending ? 'descending' : 'ascending'
  }

  // --- position ---

  /** Move to an exact position, and take the scrollbar along. */
  function moveTo(target: number): void {
    top = map.clamp(target)
    placeScrollbar()
    requestFrame()
  }

  function placeScrollbar(): void {
    const wanted = map.toDom(top)
    if (Math.abs(scroller.scrollTop - wanted) >= 1) scroller.scrollTop = wanted
    // read back, as browsers round it
    domTop = scroller.scrollTop
    isDomMoved = false
  }

  function requestFrame(): void {
    lastMoved = performance.now()
    if (frameRequest === 0) frameRequest = requestAnimationFrame(onFrame)
  }

  function onFrame(time: number): void {
    frameRequest = 0
    if (meter.frame(time)) settings = meter.settings
    if (isDomMoved) {
      isDomMoved = false
      const next = scroller.scrollTop
      top = map.afterDomScroll(top, domTop, next)
      domTop = next
    } else if (glideTo !== null) {
      const rest = glideTo - top
      const isThere = Math.abs(rest) < 1
      top = map.clamp(isThere ? glideTo : top + rest * GLIDE)
      if (isThere) glideTo = null
      placeScrollbar()
      lastMoved = performance.now()
    }
    if (performance.now() - lastMoved < IDLE_MS) {
      frameRequest = requestAnimationFrame(onFrame)
    } else {
      meter.stop()
      // small steps move the scrollbar too far in a scaled table
      if (map.isScaled) placeScrollbar()
    }
  }

  function onScroll(): void {
    // also comes after our own changes
    if (Math.abs(scroller.scrollTop - domTop) < 1) return
    isDomMoved = true
    glideTo = null
    requestFrame()
  }

  /** The browser scrolls a table of ordinary height by itself. In a scaled one, its pixels would be many rows. */
  function onWheel(event: WheelEvent): void {
    const isSideways = event.shiftKey || Math.abs(event.deltaX) > Math.abs(event.deltaY)
    if (!map.isScaled || event.ctrlKey || isSideways) return
    event.preventDefault()
    const unit = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? ROW_HEIGHT
      : event.deltaMode === WheelEvent.DOM_DELTA_PAGE ? map.viewHeight : 1
    const step = event.deltaY * unit
    if (settings.isSmooth && Math.abs(step) >= NOTCH) {
      glideTo = map.clamp((glideTo ?? top) + step)
      requestFrame()
    } else {
      glideTo = null
      moveTo(top + step)
    }
  }

  export function goToRow(index: number): void {
    active = Math.max(0, Math.min(total - 1, index))
    glideTo = null
    moveTo(map.topOfRow(active))
  }

  export function focus(): void {
    scroller.focus({ preventScroll: true })
  }

  // --- keyboard and mouse ---

  function moveActive(index: number, target: number): void {
    active = Math.max(0, Math.min(total - 1, index))
    glideTo = null
    moveTo(map.reveal(map.clamp(target), active))
    // once a variant is selected, its details follow the keyboard
    if (selectedId !== null) select(active)
  }

  /** The active row, else the selected one, if it can be seen. */
  function currentRow(): number | null {
    const isVisible = (index: number) => index >= firstVisible && index <= lastVisible
    if (active !== null) return isVisible(active) ? active : null
    if (selectedId === null) return null
    return indexes.find((index) => isVisible(index) && view.row(index)?.[idPosition] === selectedId) ?? null
  }

  function onKeydown(event: KeyboardEvent): void {
    if (total === 0 || event.altKey || event.metaKey) return
    const current = currentRow()
    const page = map.rowsPerPage
    switch (event.key) {
      case 'ArrowDown':
        moveActive(current === null ? firstVisible : current + 1, top)
        break
      case 'ArrowUp':
        moveActive(current === null ? lastVisible : current - 1, top)
        break
      case 'PageDown':
        moveActive((current ?? firstVisible) + page, top + page * ROW_HEIGHT)
        break
      case 'PageUp':
        moveActive((current ?? firstVisible) - page, top - page * ROW_HEIGHT)
        break
      case 'Home':
        moveActive(0, 0)
        break
      case 'End':
        moveActive(total - 1, map.maxTop)
        break
      case 'Enter':
      case ' ':
        // these also press the buttons in the header
        if (event.target !== scroller) return
        if (current !== null) select(current)
        break
      default:
        return
    }
    event.preventDefault()
  }

  function select(index: number): void {
    const id = view.row(index)?.[idPosition]
    // while another order is loading, the rows are still the old ones, but their ids are right
    awaited = typeof id === 'number' ? null : index
    if (typeof id === 'number') onSelect(id)
  }

  function onClick(event: MouseEvent): void {
    const row = (event.target as Element).closest<HTMLElement>('[data-index]')
    if (!row) return
    active = Number(row.dataset.index)
    select(active)
  }

  // --- reactions ---

  $effect(() => {
    void version
    untrack(() => {
      if (awaited !== null && view.row(awaited) !== undefined) select(awaited)
    })
  })

  $effect(() => {
    // a new order starts at the top; the first one starts where the URL says
    if (revision > 1) untrack(() => {
      active = null
      awaited = null
      glideTo = null
      moveTo(0)
    })
  })

  $effect(() => {
    // the height of the window or the number of rows has changed
    void map
    untrack(() => {
      if (boxHeight === 0) return
      if (!isPlaced) {
        isPlaced = true
        moveTo(map.topOfRow(initialRow))
      } else {
        moveTo(top)
      }
    })
  })

  $effect(() => {
    void revision
    if (boxHeight > 0) view.show(firstVisible, lastVisible, settings.prefetch)
  })

  $effect(() => {
    if (boxHeight > 0) onVisible({ first: firstVisible, last: lastVisible })
  })

  onMount(() => {
    const observer = new ResizeObserver(() => (boxHeight = scroller.clientHeight))
    observer.observe(scroller)
    boxHeight = scroller.clientHeight
    // Svelte makes wheel listeners passive, which could not stop the browser from scrolling
    scroller.addEventListener('wheel', onWheel, { passive: false })
    return () => {
      observer.disconnect()
      cancelAnimationFrame(frameRequest)
    }
  })
</script>

<div class={['table', { loading: isLoading }]} role="grid" aria-label={label} aria-rowcount={total + 1}
     aria-colcount={columns.length} aria-busy={isLoading} aria-activedescendant={activeId} tabindex="0"
     bind:this={scroller} onscroll={onScroll} onkeydown={onKeydown} onclick={onClick}>
  <div role="presentation" style:height="{map.domHeight + HEADER_HEIGHT}px" style:min-width="{width}px">
    <div class="stage" role="presentation" style:height="{boxHeight}px">
      <div class="table-header" role="row" data-tour="header" aria-rowindex={1} style:height="{HEADER_HEIGHT}px"
           style:grid-template-columns={grid}>
        {#each columns as column, i (column.id)}
          <div role="columnheader" aria-colindex={i + 1} aria-sort={ariaSort(column)} class={{ numeric: column.isNumeric }}>
            {#if column.sort}
              {const name = $derived(column.sort)}
              <button type="button" {@attach tip(column.term, 'sorting')} onclick={() => onSort(name)}>
                {column.label}<span class="arrow" aria-hidden="true"
                >{sort?.column !== name ? '↕' : sort.descending ? '▼' : '▲'}</span>
              </button>
            {:else}
              <Term id={column.term}>{column.label}</Term>
            {/if}
          </div>
        {/each}
      </div>
      <div class="table-rows" role="rowgroup" style:height="{map.viewHeight}px">
        <div role="presentation" style:transform="translateY({Math.round(anchor * ROW_HEIGHT - top)}px)">
          {#each indexes as index, slot (slot)}
            {const row = $derived(rowAt(index, version))}
            {const isSelected = $derived(row !== undefined && row[idPosition] === selectedId)}
            <div role="row" id="row-{index}" data-index={index} aria-rowindex={index + 2} aria-selected={isSelected}
                 class={['table-row', { odd: index % 2 === 1, active: index === active, selected: isSelected }]}
                 aria-busy={row === undefined} style:height="{ROW_HEIGHT}px" style:grid-template-columns={grid}
                 style:transform="translateY({(index - anchor) * ROW_HEIGHT}px)">
              {#if row}
                {const get = $derived(makeGetter(row, positions))}
                {#each columns as column, i (column.id)}
                  {const text = $derived(column.text(get))}
                  <div role="gridcell" aria-colindex={i + 1} class={{ numeric: column.isNumeric }}
                       title={(column.fullText?.(get) ?? text) || undefined}>{text}</div>
                {/each}
              {:else}
                <div role="gridcell" class="placeholder" aria-label="loading"></div>
              {/if}
            </div>
          {/each}
        </div>
      </div>
    </div>
  </div>
</div>
