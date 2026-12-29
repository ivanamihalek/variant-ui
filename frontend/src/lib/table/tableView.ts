/** The rows behind the table in their current order, wherever they are sorted. Does not depend on the DOM or Svelte. */

import type { BusyNotice, Flavor, RequestOptions, Row, RowPage } from '../api'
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
}

export interface TableViewOptions {
  flavor: Flavor
  fingerprint: string
  /** the number of rows, as far as known; a filtered result may have fewer */
  expectedTotal: number
  sort: Sort | null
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
  private cache: BlockCache | null = null
  /** the whole result, in the order shown */
  private whole: Row[] | null = null
  private request: AbortController | null = null
  private timer: ReturnType<typeof setTimeout> | undefined
  private isDisposed = false

  constructor(private readonly options: TableViewOptions) {
    this.sort = options.sort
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

  /** Sort in the browser at once if possible, else ask the server after a pause without further changes. */
  setSort(sort: Sort | null): void {
    this.sort = sort
    this.cancelLoad()
    this.loadError = null
    this.busy = null
    if (this.whole && canSortInBrowser(sort, this.options.flavor)) {
      this.showWhole(sortRows(this.whole, this.columns, sort))
    } else if (this.revision > 0 && isSameSort(sort, this.shownSort)) {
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
    const sort = this.sort
    try {
      if (this.total > MAX_ROWS_IN_BROWSER) {
        const offset = Math.floor(Math.min(row, this.total - 1) / BLOCK_SIZE) * BLOCK_SIZE
        const page = await this.fetch({ offset, limit: BLOCK_SIZE, sort }, request.signal)
        if (this.request !== request) return
        this.total = page.total
        if (page.total > MAX_ROWS_IN_BROWSER) {
          this.showBlocks(sort, page)
          return
        }
      }
      const rows = await this.fetchWhole(sort, request)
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
  private async fetchWhole(sort: Sort | null, request: AbortController): Promise<Row[]> {
    const rows: Row[] = []
    do {
      const page = await this.fetch({ offset: rows.length, limit: LARGEST_PAGE, sort }, request.signal)
      if (this.request !== request) return []
      this.total = page.total
      if (page.rows.length === 0) break
      rows.push(...page.rows)
    } while (rows.length < this.total)
    return rows
  }

  private showWhole(rows: Row[]): void {
    this.cache?.dispose()
    this.cache = null
    this.whole = rows
    this.total = rows.length
    this.finish()
  }

  private showBlocks(sort: Sort | null, page: RowPage): void {
    this.cache?.dispose()
    this.whole = null
    this.cache = new BlockCache({
      total: page.total,
      fetchBlock: async (offset, limit, signal) => (await this.fetch({ offset, limit, sort }, signal)).rows,
      onChange: this.options.onChange,
    })
    this.cache.put(page.offset, page.rows)
    this.finish()
  }

  private finish(): void {
    this.shownSort = this.sort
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
