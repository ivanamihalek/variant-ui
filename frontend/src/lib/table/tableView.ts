/** The rows behind the table in their current order, wherever they are sorted. Does not depend on the DOM or Svelte. */

import type { BusyNotice, Flavor, RequestOptions, Row, RowPage, RowsQuery } from '../api'
import { BLOCK_SIZE, BlockCache } from './blockCache'
import { canSortInBrowser, isSameSort, sortRows, type Sort } from './sorting'

/** Up to this number of rows, the whole result is fetched and sorted in the browser. */
export const MAX_ROWS_IN_BROWSER = 2000
export const LARGEST_PAGE = 500
export const SORT_DELAY_MS = 250

export interface PageRequest {
  offset: number
  limit: number
  sort: Sort | null
  /** filters and sample, as parameters of the API */
  filters?: RowsQuery
}

export interface TableViewOptions {
  flavor: Flavor
  fingerprint: string
  /** the number of rows, as far as known; a filtered result may have fewer */
  expectedTotal: number
  sort: Sort | null
  filters?: RowsQuery
  /** the first row to be shown */
  row: number
  fetchPage: (page: PageRequest, options: RequestOptions) => Promise<RowPage>
  onChange: () => void
  /** The index is not the one it was, so the ids and the number of rows may be wrong. */
  onRebuilt: () => void
}

export class TableView {
  /** as chosen by the user; the rows may still be in the previous order, see `isLoading` */
  sort: Sort | null
  total: number
  columns: string[] = []
  sample: string | null = null
  isLoading = true
  busy: BusyNotice | null = null
  /** Increases whenever other rows, or another order, take the place of the current ones. */
  revision = 0
  private loadError: unknown = null
  private shownSort: Sort | null = null
  private filters: RowsQuery | undefined
  private shownFilters: RowsQuery | undefined
  private cache: BlockCache | null = null
  /** the whole result, in the order shown */
  private whole: Row[] | null = null
  private request: AbortController | null = null
  private timer: ReturnType<typeof setTimeout> | undefined
  private isDisposed = false

  constructor(private readonly options: TableViewOptions) {
    this.sort = options.sort
    this.filters = options.filters
    this.total = options.expectedTotal
    void this.load(options.row)
  }

  get error(): unknown {
    return this.loadError ?? this.cache?.error ?? null
  }

  row(index: number): Row | undefined {
    return this.whole ? this.whole[index] : this.cache?.row(index)
  }

  show(first: number, last: number, prefetch: number): void {
    this.cache?.show(first, last, prefetch)
  }

  /** Where a variant is, if that can be told without asking the server. */
  indexOf(id: number): number | null {
    if (this.whole) {
      const index = this.whole.findIndex((row) => row[this.columns.indexOf('id')] === id)
      return index < 0 ? null : index
    }
    // ids are numbered in the order of the file
    const isWholeFile = this.shownSort === null && this.total === this.options.expectedTotal
    return this.cache && isWholeFile ? id - 1 : null
  }

  /** Ask the server at once, so the caller has to wait for a pause in typing. The old rows stay until then. */
  setFilters(filters: RowsQuery): void {
    this.filters = filters
    this.cancelLoad()
    this.busy = null
    this.isLoading = true
    this.cache?.pause()
    void this.load(0)
    this.options.onChange()
  }

  /** Sort in the browser at once if possible, else ask the server after a pause without further changes. */
  setSort(sort: Sort | null): void {
    this.sort = sort
    this.cancelLoad()
    this.loadError = null
    this.busy = null
    const isSameRows = this.filters === this.shownFilters
    if (this.whole && isSameRows && canSortInBrowser(sort, this.options.flavor)) {
      this.showWhole(sortRows(this.whole, this.columns, sort))
    } else if (this.revision > 0 && isSameRows && isSameSort(sort, this.shownSort)) {
      this.isLoading = false
      this.cache?.resume()
    } else {
      this.isLoading = true
      this.cache?.pause()
      this.timer = setTimeout(() => void this.load(0), SORT_DELAY_MS)
    }
    this.options.onChange()
  }

  retry(): void {
    if (this.loadError !== null) {
      this.isLoading = true
      void this.load(this.revision === 0 ? this.options.row : 0)
    } else {
      this.cache?.retry()
    }
    this.options.onChange()
  }

  dispose(): void {
    this.isDisposed = true
    this.cancelLoad()
    this.cache?.dispose()
  }

  private cancelLoad(): void {
    clearTimeout(this.timer)
    this.request?.abort()
    this.request = null
  }

  private async load(row: number): Promise<void> {
    const request = new AbortController()
    this.request = request
    this.loadError = null
    const { sort, filters } = this
    const isTotalKnown = this.revision > 0 && filters === this.shownFilters
    const expectedTotal = isTotalKnown ? this.total : this.options.expectedTotal
    try {
      if (expectedTotal > MAX_ROWS_IN_BROWSER) {
        const offset = Math.floor(Math.min(row, expectedTotal - 1) / BLOCK_SIZE) * BLOCK_SIZE
        const page = await this.fetch({ offset, limit: BLOCK_SIZE, sort, filters }, request.signal)
        if (this.request !== request) return
        if (page.total > MAX_ROWS_IN_BROWSER) {
          this.showBlocks(page)
          return
        }
      }
      const rows = await this.fetchWhole(request)
      if (this.request === request) this.showWhole(rows)
    } catch (error) {
      if (this.request !== request) return
      this.isLoading = false
      this.busy = null
      this.loadError = error
    } finally {
      if (this.request === request) {
        this.request = null
        this.options.onChange()
      }
    }
  }

  /** One page after the other, in the order given by the server. */
  private async fetchWhole(request: AbortController): Promise<Row[]> {
    const { sort, filters } = this
    const rows: Row[] = []
    let total = 0
    do {
      const page = await this.fetch({ offset: rows.length, limit: LARGEST_PAGE, sort, filters }, request.signal)
      if (this.request !== request) return []
      total = page.total
      if (page.rows.length === 0) break
      rows.push(...page.rows)
    } while (rows.length < total)
    return rows
  }

  private showWhole(rows: Row[]): void {
    this.cache?.dispose()
    this.cache = null
    this.whole = rows
    this.total = rows.length
    this.finish()
  }

  private showBlocks(page: RowPage): void {
    const { sort, filters } = this
    this.cache?.dispose()
    this.whole = null
    this.total = page.total
    this.cache = new BlockCache({
      total: page.total,
      fetchBlock: async (offset, limit, signal) => (await this.fetch({ offset, limit, sort, filters }, signal)).rows,
      onChange: this.options.onChange,
    })
    this.cache.put(page.offset, page.rows)
    this.finish()
  }

  private finish(): void {
    this.shownSort = this.sort
    this.shownFilters = this.filters
    this.isLoading = false
    this.revision++
  }

  private async fetch(page: PageRequest, signal: AbortSignal): Promise<RowPage> {
    const onBusy = (notice: BusyNotice) => {
      this.busy = notice
      this.options.onChange()
    }
    let result: RowPage
    try {
      result = await this.options.fetchPage(page, { signal, onBusy })
    } finally {
      this.busy = null
    }
    if (signal.aborted || this.isDisposed) return result
    this.columns = result.columns
    this.sample = result.sample
    if (result.fingerprint !== this.options.fingerprint) {
      this.dispose()
      this.options.onRebuilt()
    }
    return result
  }
}
