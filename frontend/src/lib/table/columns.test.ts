import { expect, test } from 'vitest'
import type { Value } from '../api'
import { chooseColumns, COLUMNS, makeGetter } from './columns'

const VALUES: Record<string, Value> = {
  contig: 'chr2', pos: 217432707, ref: 'GTACACGGT', alt: 'G', gene: 'FAKE26', depth: 1200, qual: 43, gnomad_af: 0.000032,
  gnomad_hom: 0, phase_set: '217432707', haplotype: '0|1', phenotypes: null, cds_change: null, protein_change: null }
const names = Object.keys(VALUES)
const get = makeGetter(Object.values(VALUES), new Map(names.map((name, i) => [name, i])))
const written = (id: string) => COLUMNS.find((column) => column.id === id)!.text(get)

test('writes the values', () => {
  expect(COLUMNS.map(({ id }) => [id, written(id)])).toEqual([
    ['location', 'chr2:217,432,707'], ['change', 'GTACAC…>G'], ['gene', 'FAKE26'], ['cds_change', ''],
    ['protein_change', ''], ['depth', '1,200'], ['qual', '43.00'], ['gnomad_af', '3.20e-05'], ['gnomad_hom', '0'],
    ['phase', '217432707 0|1'], ['phenotypes', '']])
  expect(COLUMNS[1]!.fullText!(get)).toBe('GTACACGGT>G')
})

test('hides columns without data', () => {
  const { shown, hidden } = chooseColumns(['pos', 'ref', 'alt', 'depth', 'haplotype'])
  expect(shown.map(({ id }) => id)).toEqual(['location', 'change', 'depth', 'phase'])
  expect(shown.length + hidden.length).toBe(COLUMNS.length)
})

test('a column missing from the response is empty', () => expect(get('new_column')).toBeNull())
