/** Sort state, and sorting of small results in the browser. The order is the same as that of the server. */

import type { Flavor, Row, Value } from '../api'

export const SORT_COLUMNS = ['position', 'type', 'size', 'qual', 'filter', 'gene', 'consequence', 'impact', 'gnomad_af',
                             'gnomad_hom', 'genotype', 'depth', 'alt_depth', 'vaf', 'genotype_quality'] as const
export type SortColumn = (typeof SORT_COLUMNS)[number]

export interface Sort {
  column: SortColumn
  descending: boolean
}

const IMPACT_SEVERITY: Record<string, number> = { MODIFIER: 1, LOW: 2, MODERATE: 3, HIGH: 4 }
const FIRST_SURROGATE = 0xd800
const AFTER_SURROGATES = 0xe000

export function parseSort(column: string | null, descending: string | null): Sort | null {
  const known = SORT_COLUMNS.find((name) => name === column)
  return known ? { column: known, descending: descending === 'true' } : null
}

export function isSameSort(a: Sort | null, b: Sort | null): boolean {
  return a?.column === b?.column && a?.descending === b?.descending
}

/** Ascending, then descending, then the order of the file. */
export function nextSort(current: Sort | null, column: SortColumn): Sort | null {
  if (current?.column !== column) return { column, descending: false }
  return current.descending ? null : { column, descending: true }
}

/** The rows of a prioritized file do not tell the order of the contigs. */
export function canSortInBrowser(sort: Sort | null, flavor: Flavor): boolean {
  return sort?.column !== 'position' || flavor !== 'prioritized'
}

/** By code points, as in Python and SQLite. JavaScript compares UTF-16 units, which puts U+10000 before U+E000. */
export function compareText(a: string, b: string): number {
  const length = Math.min(a.length, b.length)
  for (let i = 0; i < length; i++) {
    const x = a.charCodeAt(i)
    const y = b.charCodeAt(i)
    if (x === y) continue
    const isSurrogateX = x >= FIRST_SURROGATE && x < AFTER_SURROGATES
    const isSurrogateY = y >= FIRST_SURROGATE && y < AFTER_SURROGATES
    if (isSurrogateX !== isSurrogateY) return isSurrogateX ? 1 : -1
    return x - y
  }
  return a.length - b.length
}

function compareValues(a: Exclude<Value, null>, b: Exclude<Value, null>): number {
  return typeof a === 'number' && typeof b === 'number' ? a - b : compareText(String(a), String(b))
}

/** For each row the start of its site: rows at one position are equal, and ids are in genomic order. */
function positionKeys(byId: Row[], contig: number, pos: number): number[] {
  const keys: number[] = []
  byId.forEach((row, i) => {
    const before = byId[i - 1]
    const isSameSite = before !== undefined && before[contig] === row[contig] && before[pos] === row[pos]
    keys.push(isSameSite ? keys[i - 1]! : i)
  })
  return keys
}

/** A sorted copy. The rows have to be the whole result. Missing values come last, and ties are in the order of ids. */
export function sortRows(rows: readonly Row[], columns: readonly string[], sort: Sort | null): Row[] {
  const id = columns.indexOf('id')
  const byId = [...rows].sort((a, b) => (a[id] as number) - (b[id] as number))
  if (sort === null) return byId
  let keys: Value[]
  if (sort.column === 'position') {
    keys = positionKeys(byId, columns.indexOf('contig'), columns.indexOf('pos'))
  } else {
    const position = columns.indexOf(sort.column)
    keys = byId.map((row) => row[position] ?? null)
    if (sort.column === 'impact') keys = keys.map((value) => IMPACT_SEVERITY[value ?? ''] ?? null)
  }
  const direction = sort.descending ? -1 : 1
  const order = keys.map((_, i) => i).sort((i, j) => {
    const a = keys[i]!
    const b = keys[j]!
    if (a === null || b === null) return Number(a === null) - Number(b === null) || i - j
    return direction * compareValues(a, b) || i - j
  })
  return order.map((i) => byId[i]!)
}
