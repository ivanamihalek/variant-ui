import { describe, expect, test } from 'vitest'
import type { Flavor, Row } from '../api'
import recorded from './fixtures/orders.json'
import { canSortInBrowser, compareText, nextSort, SORT_COLUMNS, sortRows, type Sort } from './sorting'

interface Recording {
  columns: string[]
  rows: Row[]
  orders: { sort: Sort; ids: number[] }[]
}

describe.each(Object.entries(recorded as unknown as Record<Flavor, Recording>))('%s file', (flavor, recording) => {
  const { columns, rows, orders } = recording
  // from another order than that of the file, as after an earlier sort
  const shuffled = [...rows].reverse()

  test('has a recording for every column and direction', () => {
    expect(orders.map(({ sort }) => `${sort.column} ${sort.descending}`))
      .toEqual(SORT_COLUMNS.flatMap((column) => [`${column} false`, `${column} true`]))
  })

  test('without sorting, rows are in the order of the file', () => {
    expect(sortRows(shuffled, columns, null)).toEqual(rows)
  })

  const usable = orders.filter(({ sort }) => canSortInBrowser(sort, flavor as Flavor))
  test.each(usable.map(({ sort, ids }) => [sort.column, sort.descending ? 'descending' : 'ascending', sort, ids] as const))(
    '%s %s is sorted as by the server', (_column, _direction, sort, ids) => {
      expect(sortRows(shuffled, columns, sort).map((row) => row[0])).toEqual(ids)
    })
})

test('the recording has the difficult cases', () => {
  const { columns, rows } = recorded.annotated
  const values = (name: string) => rows.map((row) => row[columns.indexOf(name)])
  for (const name of ['qual', 'gene', 'impact', 'gnomad_af', 'gnomad_hom', 'depth', 'filter']) {
    expect(values(name)).toContain(null)
    expect(new Set(values(name)).size).toBeGreaterThan(2)
  }
  const sites = rows.map((row) => `${row[columns.indexOf('contig')]}:${row[columns.indexOf('pos')]}`)
  expect(new Set(sites).size).toBeLessThan(sites.length - 5)
})

test('only the position in a prioritized file is left to the server', () => {
  const position: Sort = { column: 'position', descending: true }
  expect(canSortInBrowser(position, 'prioritized')).toBe(false)
  expect(canSortInBrowser(position, 'annotated')).toBe(true)
  expect(canSortInBrowser({ column: 'gene', descending: true }, 'prioritized')).toBe(true)
  expect(canSortInBrowser(null, 'prioritized')).toBe(true)
})

test('text is compared by code points', () => {
  const sorted = ['', 'A', 'AB', 'B', 'a', '\u00e9', '\uff21', '\u{1d504}', '\u{1d505}']
  expect([...sorted].reverse().sort(compareText)).toEqual(sorted)
})

test('three clicks lead back to the order of the file', () => {
  const first = nextSort(null, 'gene')
  const second = nextSort(first, 'gene')
  expect([first, second, nextSort(second, 'gene')]).toEqual([
    { column: 'gene', descending: false }, { column: 'gene', descending: true }, null])
  expect(nextSort(second, 'qual')).toEqual({ column: 'qual', descending: false })
})
