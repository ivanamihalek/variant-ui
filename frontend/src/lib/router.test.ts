import { expect, test } from 'vitest'
import { formatRoute, parseRoute, variantsRoute, type Route } from './router'

const parse = (path: string) => parseRoute(new URL(path, 'http://localhost'))

test.each<Route>([
  { page: 'datasets' },
  variantsRoute('germline.demo'),
  { page: 'variants', dataset: 'a &=ä%/', flavor: 'raw', sort: { column: 'gene', descending: true }, row: 1199, variant: 7 },
  { page: 'variants', dataset: 'x', flavor: 'prioritized', sort: { column: 'qual', descending: false }, row: 0, variant: null },
])('survives the way through the URL: %o', (route) => expect(parse(formatRoute(route))).toEqual(route))

test('rows are counted from 1 in the URL', () => {
  expect(formatRoute({ ...variantsRoute('x'), row: 9 })).toBe('/variants?dataset=x&row=10')
})

test('ignores nonsense', () => {
  expect(parse('/variants?dataset=x&flavor=best&sort=drop&row=-4&variant=1e3')).toEqual(variantsRoute('x'))
  expect(parse('/variants')).toEqual({ page: 'unknown' })
  expect(parse('/elsewhere')).toEqual({ page: 'unknown' })
})
