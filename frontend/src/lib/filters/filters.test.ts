import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { chipsOf, draftOf, FILTER_DELAY_MS, FilterSender, filterProblem, hasFilters, NO_FILTERS, parseFilters, readDraft,
         toQuery, writeFilters, type Draft, type Filters } from './filters'

const ALL: Filters = {
  gene: 'BRCA1', region: 'chr17:1-200', impact: ['HIGH', 'LOW'], type: ['snv'], pass_only: true, min_depth: 0,
  min_quality: 30.5, min_vaf: 0.05, max_gnomad_af: 0.001, include_missing_af: false, phase_set: 'a b&c' }
const some = (change: Partial<Filters>): Filters => ({ ...NO_FILTERS, ...change })
const draft = (change: Partial<Draft>) => readDraft({ ...draftOf(NO_FILTERS), ...change })

beforeEach(() => void vi.useFakeTimers())
afterEach(() => void vi.useRealTimers())

test.each([ALL, some({}), some({ gene: 'x' }), some({ max_gnomad_af: 0 })])('to the URL and back: %o', (filters) => {
  const query = new URLSearchParams({ dataset: 'x' })
  writeFilters(filters, query)
  expect(parseFilters(new URLSearchParams(query.toString()))).toEqual(filters)
})

test('a URL without filters, and one with nonsense', () => {
  expect(parseFilters(new URLSearchParams('dataset=x'))).toBeNull()
  expect(parseFilters(new URLSearchParams('min_vaf=7&impact=BAD&min_depth=1.5&min_quality=-1&gene='))).toEqual(NO_FILTERS)
})

test('sends only what matters', () => {
  expect(toQuery(some({}))).toEqual({})
  expect(toQuery(some({ min_depth: 0, impact: ['LOW', 'HIGH'] }))).toEqual({ min_depth: 0, impact: ['HIGH', 'LOW'] })
  // without a limit it has no effect, and a phase set means nothing without its contig
  expect(toQuery(some({ include_missing_af: false, phase_set: '7' }))).toEqual({})
  expect(toQuery(some({ phase_set: '7', region: 'chr1' }))).toEqual({ phase_set: '7', region: 'chr1' })
})

test('removing the chips one by one leaves no filters', () => {
  let filters = ALL
  const labels: string[] = []
  while (hasFilters(filters)) {
    const [chip] = chipsOf(filters)
    labels.push(chip!.label)
    filters = chip!.without
  }
  expect(labels).toEqual(['Gene BRCA1', 'Phase set a b&c on chr17:1-200', 'Impact HIGH or LOW', 'Type SNV', 'PASS only',
    'Depth at least 0', 'Quality at least 30.50', 'VAF at least 0.05', 'gnomAD frequency at most 1.00e-03, and known'])
})

test('fields hold what the filters say', () => expect(readDraft(draftOf(ALL))).toEqual({ filters: ALL, problems: {} }))

test.each(['c', 'chr', 'chr7:', 'chr7:100-', 'chr7:100,', 'chr7:200-100'])('%s is not sent', (region) => {
  const { filters, problems } = draft({ region })
  expect(filters).toBeNull()
  expect(Object.keys(problems)).toEqual(['region'])
})

test('reads what is typed', () => {
  expect(draft({ region: ' chr7:55,000,000 - 55,200,000 ' }).filters!.region).toBe('chr7:55000000-55200000')
  expect(draft({ gene: '  ', min_depth: '1,000' }).filters).toEqual(some({ min_depth: 1000 }))
  expect(draft({ min_depth: '2.5', min_quality: 'x' }).problems).toHaveProperty('min_depth')
  expect(draft({ min_depth: '2.5', min_quality: 'x' }).problems).toHaveProperty('min_quality')
})

test('typing or dragging quickly sends one request', () => {
  const send = vi.fn()
  const sender = new FilterSender(some({}), send)
  for (const gene of ['B', 'BR', 'BRC', 'BRCA', 'BRCA1']) {
    sender.propose(some({ gene }))
    vi.advanceTimersByTime(FILTER_DELAY_MS - 100)
  }
  for (let step = 1; step <= 10; step++) {
    sender.propose(some({ gene: 'BRCA1', min_vaf: step / 20 }))
    vi.advanceTimersByTime(30)
  }
  expect(send).not.toHaveBeenCalled()
  vi.advanceTimersByTime(5000)
  expect(send.mock.calls).toEqual([[some({ gene: 'BRCA1', min_vaf: 0.5 })]])
})

test('unchanged or unfinished values are not sent', () => {
  const send = vi.fn()
  const sender = new FilterSender(some({ gene: 'A' }), send)
  sender.propose(some({ gene: 'AB' }))
  sender.propose(some({ gene: 'A' }))
  vi.advanceTimersByTime(5000)
  sender.propose(some({ gene: 'AB' }))
  sender.propose(null)
  vi.advanceTimersByTime(5000)
  sender.propose(some({ gene: 'AB' }))
  sender.reset(some({}))
  vi.advanceTimersByTime(5000)
  expect(send).not.toHaveBeenCalled()
})

test('finds the filter that the server complains about', () => {
  expect(filterProblem('region: the start is after the end')).toEqual({ name: 'region', text: 'the start is after the end' })
  expect(filterProblem('impact.0: Input should be')).toMatchObject({ name: 'impact' })
  expect(filterProblem('limit: too large')).toBeNull()
  expect(filterProblem('The server is busy')).toBeNull()
})
