import { expect, test } from 'vitest'
import { NO_FILTERS } from './filters/filters'
import { formatRoute, parseRoute, variantsRoute, type Route } from './router'

const parse = (path: string) => parseRoute(new URL(path, 'http://localhost'))

test.each<Route>([
  { page: 'datasets' },
  { page: 'help', topic: 'phasing', anchor: null },
  { page: 'help', topic: 'glossary', anchor: 'vaf' },
  variantsRoute('germline.demo'),
  { page: 'gene', dataset: 'a &=b', flavor: 'annotated', variant: 3 },
  { ...variantsRoute('a &=ä%/', 'raw'), sort: { column: 'gene', descending: true }, row: 1199, variant: 7 },
  { ...variantsRoute('x', 'prioritized'), sort: { column: 'qual', descending: false } },
  { ...variantsRoute('x'), filters: { ...NO_FILTERS, gene: 'A&B', impact: ['HIGH', 'LOW'] }, sample: 'a b' },
  { ...variantsRoute('x'), filters: { ...NO_FILTERS } },
])('survives the way through the URL: %o', (route) => expect(parse(formatRoute(route))).toEqual(route))

test('rows are counted from 1 in the URL', () => {
  expect(formatRoute({ ...variantsRoute('x'), row: 9 })).toBe('/variants?dataset=x&row=10')
})

test('ignores nonsense', () => {
  expect(parse('/variants?dataset=x&flavor=best&sort=drop&row=-4&variant=1e3')).toEqual(variantsRoute('x'))
  expect(parse('/variants')).toEqual({ page: 'unknown' })
  expect(parse('/gene?dataset=x&flavor=best&variant=1')).toEqual({ page: 'unknown' })
  expect(parse('/gene?dataset=x&flavor=raw')).toEqual({ page: 'unknown' })
  expect(parse('/elsewhere')).toEqual({ page: 'unknown' })
  expect(parse('/help/elsewhere')).toEqual({ page: 'unknown' })
})
