import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Row } from '../api'
import { BLOCK_SIZE, BlockCache, type BlockCacheOptions } from './blockCache'

interface Call {
  block: number
  limit: number
  signal: AbortSignal
  answer: () => void
  fail: (error: Error) => void
}

const SETTLE_MS = 100

function setUp(options: Partial<BlockCacheOptions> = {}) {
  const calls: Call[] = []
  const onChange = vi.fn()
  const cache = new BlockCache({
    total: 1_000_000,
    settleMs: SETTLE_MS,
    onChange,
    // on purpose, a cancelled request can still be answered
    fetchBlock: (offset, limit, signal) => new Promise<Row[]>((resolve, reject) => {
      const rows = Array.from({ length: limit }, (_, i) => [offset + i])
      calls.push({ block: offset / BLOCK_SIZE, limit, signal, answer: () => resolve(rows), fail: reject })
    }),
    ...options,
  })
  return { cache, calls, onChange, blocks: () => calls.map(({ block }) => block) }
}

const settle = () => vi.advanceTimersByTimeAsync(0)

beforeEach(() => void vi.useFakeTimers())
afterEach(() => void vi.useRealTimers())

test('fetches visible blocks first, then ahead in the direction of travel', async () => {
  const { cache, calls, blocks } = setUp()
  cache.show(150, 230, 1)
  expect(blocks()).toEqual([0, 1, 2])
  calls.forEach((call) => call.answer())
  await settle()
  expect(cache.row(399)).toEqual([399])
  expect(cache.row(600)).toBeUndefined()
  cache.show(2000, 2030, 0)
  await vi.advanceTimersByTimeAsync(SETTLE_MS)
  cache.show(1990, 2020, 1)
  expect(blocks().slice(3)).toEqual([10, 9, 8])
})

test('has a limited number of requests under way', async () => {
  const { cache, calls, blocks } = setUp({ maxRequests: 2 })
  cache.show(0, 30, 4)
  expect(blocks()).toEqual([0, 1])
  calls[0]!.answer()
  await settle()
  expect(blocks()).toEqual([0, 1, 2])
})

test('does not ask twice, nor beyond the end', async () => {
  const { cache, calls } = setUp({ total: 250 })
  cache.show(190, 249, 3)
  cache.show(191, 249, 3)
  expect(calls.map(({ block, limit }) => [block, limit])).toEqual([[0, 200], [1, 50]])
})

test('cancels requests for blocks scrolled past, and ignores their answers', async () => {
  const { cache, calls, onChange } = setUp()
  cache.show(0, 30, 0)
  cache.show(5000, 5030, 0)
  expect(calls[0]!.signal.aborted).toBe(true)
  calls[0]!.answer()
  await settle()
  expect(cache.row(0)).toBeUndefined()
  expect(onChange).not.toHaveBeenCalled()
})

test('answers may come in any order', async () => {
  const { cache, calls } = setUp()
  cache.show(150, 230, 1)
  calls[2]!.answer()
  await settle()
  calls[0]!.answer()
  await settle()
  expect([cache.row(0), cache.row(200), cache.row(400)]).toEqual([[0], undefined, [400]])
})

test('a late answer to a cancelled request does not replace the new request', async () => {
  const { cache, calls } = setUp()
  cache.show(0, 30, 0)
  cache.show(5000, 5030, 0)
  cache.show(0, 30, 0)
  await vi.advanceTimersByTimeAsync(SETTLE_MS)
  expect(calls).toHaveLength(2)
  calls[0]!.fail(new Error('late'))
  await settle()
  expect(cache.error).toBeNull()
  calls[1]!.answer()
  await settle()
  expect(cache.row(0)).toEqual([0])
})

test('fetches nothing during a fast drag', async () => {
  const { cache, blocks } = setUp()
  for (let first = 10_000; first <= 100_000; first += 10_000) {
    cache.show(first, first + 30, 0)
    await vi.advanceTimersByTimeAsync(SETTLE_MS / 2)
  }
  expect(blocks()).toEqual([])
  await vi.advanceTimersByTimeAsync(SETTLE_MS)
  expect(blocks()).toEqual([500])
})

test('drops the least recently used blocks', async () => {
  const { cache, calls } = setUp({ maxBlocks: 3 })
  for (const block of [0, 1, 2, 0, 3]) {
    cache.show(block * BLOCK_SIZE, block * BLOCK_SIZE + 30, 0)
    await vi.advanceTimersByTimeAsync(SETTLE_MS)
    calls.at(-1)!.answer()
    await settle()
  }
  expect(cache.size).toBe(3)
  expect([0, 1, 2, 3].map((block) => cache.row(block * BLOCK_SIZE) !== undefined)).toEqual([true, false, true, true])
})

test('stops at an error until told to try again', async () => {
  const { cache, calls, onChange } = setUp()
  cache.show(0, 30, 0)
  calls[0]!.fail(new Error('busy'))
  await settle()
  expect(cache.error).toMatchObject({ message: 'busy' })
  expect(onChange).toHaveBeenCalledTimes(1)
  cache.show(20, 50, 1)
  expect(calls).toHaveLength(1)
  cache.retry()
  expect(calls).toHaveLength(3)
})

test('fetches nothing while paused or after the end', async () => {
  const { cache, calls } = setUp()
  cache.show(0, 30, 0)
  cache.pause()
  expect(calls[0]!.signal.aborted).toBe(true)
  cache.show(10, 40, 0)
  expect(calls).toHaveLength(1)
  cache.resume()
  expect(calls).toHaveLength(2)
  cache.dispose()
  cache.show(20, 50, 0)
  expect(calls).toHaveLength(2)
})
