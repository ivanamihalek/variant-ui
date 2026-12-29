import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError, type RequestOptions, type Row, type RowPage } from '../api'
import type { Sort } from './sorting'
import { SORT_DELAY_MS, TableView, type PageRequest, type TableViewOptions } from './tableView'

const COLUMNS = ['id', 'contig', 'pos', 'qual']
const QUAL: Sort = { column: 'qual', descending: false }
const DEPTH: Sort = { column: 'depth', descending: true }

/** A server whose ids are in the order of the file, and in reverse for any sorting. */
function setUp(total: number, options: Partial<TableViewOptions> = {}) {
  const pages: PageRequest[] = []
  const signals: AbortSignal[] = []
  const server = { fingerprint: 'f1', total, error: null as Error | null }
  const onChange = vi.fn()
  const onRebuilt = vi.fn()
  const fetchPage = async (page: PageRequest, { signal }: RequestOptions): Promise<RowPage> => {
    pages.push(page)
    signals.push(signal!)
    await new Promise((resolve) => setTimeout(resolve, 10))
    signal!.throwIfAborted()
    if (server.error) throw server.error
    const rows: Row[] = []
    for (let i = page.offset; i < Math.min(page.offset + page.limit, server.total); i++) {
      const id = page.sort ? server.total - i : i + 1
      rows.push([id, 'chr1', id, server.total - id])
    }
    return { fingerprint: server.fingerprint, is_stale: false, total: server.total, offset: page.offset, sample: null,
             columns: COLUMNS, rows }
  }
  const view = new TableView({ flavor: 'annotated', fingerprint: 'f1', expectedTotal: total, sort: null, row: 0,
                               fetchPage, onChange, onRebuilt, ...options })
  return { view, pages, signals, server, onChange, onRebuilt }
}

const wait = (ms = 200) => vi.advanceTimersByTimeAsync(ms)

beforeEach(() => void vi.useFakeTimers())
afterEach(() => void vi.useRealTimers())

test('a small table is fetched once, and then sorted without requests', async () => {
  const { view, pages } = setUp(2000)
  await wait()
  expect(pages.map(({ offset, limit }) => [offset, limit])).toEqual([[0, 500], [500, 500], [1000, 500], [1500, 500]])
  expect(view.row(1999)![0]).toBe(2000)
  view.setSort(QUAL)
  expect(view.isLoading).toBe(false)
  expect(view.row(0)![0]).toBe(2000)
  view.setSort(null)
  expect(view.row(0)![0]).toBe(1)
  await wait(5000)
  expect(pages).toHaveLength(4)
})

test('position in a small prioritized file comes from the server', async () => {
  const { view, pages } = setUp(300, { flavor: 'prioritized' })
  await wait()
  view.setSort({ column: 'position', descending: false })
  await wait(SORT_DELAY_MS + 200)
  expect(pages).toHaveLength(2)
  expect(view.row(0)![0]).toBe(300)
  view.setSort(QUAL)
  view.setSort(null)
  expect(view.row(0)![0]).toBe(1)
  await wait(5000)
  expect(pages).toHaveLength(2)
})

test('a large table starts at the given row', async () => {
  const { view, pages } = setUp(5_000_000, { row: 4_999_990 })
  await wait()
  expect(pages).toEqual([{ offset: 4_999_800, limit: 200, sort: null }])
  expect(view.row(4_999_999)![0]).toBe(5_000_000)
})

test('ten quick clicks send one request, for the last choice', async () => {
  const { view, pages } = setUp(5_000_000)
  await wait()
  pages.length = 0
  for (let i = 0; i < 10; i++) {
    view.setSort(i === 9 ? DEPTH : QUAL)
    // at once, before any request
    expect(view.sort).toEqual(i === 9 ? DEPTH : QUAL)
    await wait(20)
  }
  await wait(1000)
  expect(pages).toEqual([{ offset: 0, limit: 200, sort: DEPTH }])
  expect(view.row(0)![0]).toBe(5_000_000)
})

test('clicks that lead back to the order shown send nothing', async () => {
  const { view, pages } = setUp(5_000_000)
  await wait()
  view.setSort(QUAL)
  view.setSort(null)
  expect(view.isLoading).toBe(false)
  await wait(1000)
  expect(pages).toHaveLength(1)
})

test('only one request for a new order is under way', async () => {
  const { view, pages, signals } = setUp(5_000_000)
  await wait()
  view.setSort(QUAL)
  await wait(SORT_DELAY_MS + 5)
  expect(pages).toHaveLength(2)
  view.setSort(DEPTH)
  expect(signals[1]!.aborted).toBe(true)
  await wait(1000)
  expect(pages.map(({ sort }) => sort)).toEqual([null, QUAL, DEPTH])
  expect(view.isLoading).toBe(false)
  expect(view.error).toBeNull()
})

test('the old rows stay until the new ones are there', async () => {
  const { view } = setUp(5_000_000)
  await wait()
  const { revision } = view
  view.setSort(QUAL)
  expect(view.isLoading).toBe(true)
  expect(view.row(0)![0]).toBe(1)
  expect(view.revision).toBe(revision)
  await wait(1000)
  expect(view.revision).toBe(revision + 1)
})

test('a result that turns out to be small is sorted in the browser', async () => {
  const { view, pages } = setUp(700, { expectedTotal: 5_000_000 })
  await wait()
  expect(pages).toHaveLength(3)
  expect(view.total).toBe(700)
  view.setSort(QUAL)
  await wait(1000)
  expect(pages).toHaveLength(3)
})

test('after an error, "Try again" repeats the request', async () => {
  const { view, server } = setUp(5_000_000)
  await wait()
  server.error = new ApiError(503, 'busy')
  view.setSort(QUAL)
  await wait(1000)
  expect(view.error).toBe(server.error)
  expect(view.isLoading).toBe(false)
  server.error = null
  view.retry()
  await wait(1000)
  expect(view.error).toBeNull()
  expect(view.row(0)![0]).toBe(5_000_000)
})

test('notices a rebuilt index', async () => {
  const { view, server, onRebuilt } = setUp(5_000_000)
  await wait()
  server.fingerprint = 'f2'
  view.show(1000, 1030, 2)
  await wait(1000)
  expect(onRebuilt).toHaveBeenCalledTimes(1)
})

test('an empty table is not an error', async () => {
  const { view } = setUp(0)
  await wait()
  expect(view).toMatchObject({ total: 0, isLoading: false, error: null })
})
