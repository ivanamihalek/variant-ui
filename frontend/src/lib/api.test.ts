import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiClient, ApiError, MAX_ATTEMPTS, retryAfterMs, rowsPath } from './api'

const NOW = Date.parse('2026-01-01T00:00:00Z')

beforeEach(() => void vi.useFakeTimers({ now: NOW }))
afterEach(() => void vi.useRealTimers())

function refuse(status: number, body: string, retryAfter?: string): Response {
  return new Response(body, { status, headers: retryAfter ? { 'Retry-After': retryAfter } : {} })
}

function makeClient(answers: (() => Response)[]) {
  const times: number[] = []
  const fetcher = vi.fn(async () => {
    times.push(Date.now() - NOW)
    return (answers[times.length - 1] ?? answers.at(-1)!)()
  })
  return { client: new ApiClient(fetcher, () => 0), fetcher, times }
}

const success = () => Response.json({ datasets: [] })

test('builds paths with only the given parameters', () => {
  expect(rowsPath('a b/ä%', 'raw', {})).toBe('/api/datasets/a%20b%2F%C3%A4%25/raw/rows')
  expect(rowsPath('x', 'raw', { offset: 0, sort: undefined, impact: ['HIGH', 'LOW'], pass_only: false }))
    .toBe('/api/datasets/x/raw/rows?offset=0&impact=HIGH&impact=LOW&pass_only=false')
})

test('reads Retry-After as seconds or date', () => {
  expect(retryAfterMs('7', NOW)).toBe(7000)
  expect(retryAfterMs('Thu, 01 Jan 2026 00:00:09 GMT', NOW)).toBe(9000)
  for (const useless of [null, '', 'soon', 'Thu, 01 Jan 2015 00:00:00 GMT']) {
    expect(retryAfterMs(useless, NOW)).toBe(5000)
  }
})

test.each([
  ['503 with JSON', () => refuse(503, '{"detail": "Too many searches."}', '2'), 2000, 'Too many searches.'],
  ['503 without JSON', () => refuse(503, '<html>busy</html>'), 5000, 'The server is busy.'],
  ['429 with JSON', () => refuse(429, '{"detail": "Slow down."}'), 5000, 'Slow down.'],
  ['429 without JSON', () => refuse(429, '', '1'), 1000, 'The server is busy.'],
])('%s: waits twice as long each time, then gives up', async (_, answer, wait, detail) => {
  const { client, fetcher, times } = makeClient([answer])
  const onBusy = vi.fn()
  const result = client.datasets({ onBusy }).catch((error: unknown) => error)
  await vi.advanceTimersByTimeAsync(wait * 100)
  const error = await result
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ message: detail })
  expect(fetcher).toHaveBeenCalledTimes(MAX_ATTEMPTS)
  expect(times).toEqual([0, 1, 3, 7, 15].map((factor) => factor * wait))
  expect(onBusy).toHaveBeenCalledTimes(MAX_ATTEMPTS - 1)
})

test('adds a random part to the wait', async () => {
  const fetcher = vi.fn(async () => (fetcher.mock.calls.length === 1 ? refuse(503, '') : success()))
  const client = new ApiClient(fetcher, () => 0.5)
  const result = client.datasets()
  await vi.advanceTimersByTimeAsync(6249)
  expect(fetcher).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(1)
  expect(fetcher).toHaveBeenCalledTimes(2)
  await expect(result).resolves.toEqual({ datasets: [] })
})

test('other requests respect the wait too', async () => {
  const { client, times } = makeClient([() => refuse(503, ''), success])
  const first = client.datasets()
  await vi.advanceTimersByTimeAsync(1000)
  const second = client.datasets()
  await vi.advanceTimersByTimeAsync(10000)
  await Promise.all([first, second])
  expect(times).toEqual([0, 5000, 5000])
})

test('a wait can be cancelled', async () => {
  const { client, fetcher } = makeClient([() => refuse(503, '')])
  const request = new AbortController()
  const result = client.datasets({ signal: request.signal }).catch((error: unknown) => error)
  await vi.advanceTimersByTimeAsync(1000)
  request.abort()
  expect(await result).toMatchObject({ name: 'AbortError' })
  await vi.advanceTimersByTimeAsync(60000)
  expect(fetcher).toHaveBeenCalledTimes(1)
})

test('other errors are not repeated', async () => {
  const { client, fetcher } = makeClient([() => refuse(409, '{"detail": "Run index."}')])
  await expect(client.details('x', 'raw')).rejects.toMatchObject({ status: 409, message: 'Run index.' })
  expect(fetcher).toHaveBeenCalledTimes(1)
  const broken = new ApiClient(async () => { throw new TypeError('network') })
  await expect(broken.datasets()).rejects.toMatchObject({ status: 0 })
})
