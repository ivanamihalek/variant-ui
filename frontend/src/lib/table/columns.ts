/** The columns of the table: which data they need, and how they are written. */

import type { Row, Value } from '../api'
import { formatFloat, formatInteger, truncate } from '../format'
import type { SortColumn } from './sorting'

/** Looks up a value of one row by the name of the column in the API. */
export type Getter = (name: string) => Value

export interface Column {
  id: string
  label: string
  /** in pixels; a last column with text takes the remaining space */
  width: number
  isNumeric?: boolean
  sort?: SortColumn
  /** API columns of which at least one has to have data; always shown if empty */
  needs: string[]
  text: (get: Getter) => string
  /** the full text, if `text` may be shortened by more than the width of the column */
  fullText?: (get: Getter) => string
}

const MAX_ALLELE_LENGTH = 6

function text(value: Value): string {
  return value === null ? '' : String(value)
}

function integer(value: Value): string {
  return typeof value === 'number' ? formatInteger(value) : text(value)
}

function float(value: Value): string {
  return typeof value === 'number' ? formatFloat(value) : text(value)
}

function change(get: Getter, length: number): string {
  return `${truncate(text(get('ref')), length)}>${truncate(text(get('alt')), length)}`
}

function phase(get: Getter): string {
  return [get('phase_set'), get('haplotype')].filter((value) => value !== null).join(' ')
}

export const COLUMNS: readonly Column[] = [
  { id: 'location', label: 'Location', width: 165, sort: 'position', needs: [],
    text: (get) => `${text(get('contig'))}:${integer(get('pos'))}` },
  { id: 'change', label: 'REF>ALT', width: 145, needs: [],
    text: (get) => change(get, MAX_ALLELE_LENGTH), fullText: (get) => change(get, Infinity) },
  { id: 'gene', label: 'Gene', width: 105, sort: 'gene', needs: ['gene'], text: (get) => text(get('gene')) },
  { id: 'cds_change', label: 'CDS change', width: 140, needs: ['cds_change'], text: (get) => text(get('cds_change')) },
  { id: 'protein_change', label: 'Protein change', width: 140, needs: ['protein_change'],
    text: (get) => text(get('protein_change')) },
  { id: 'depth', label: 'Depth', width: 85, isNumeric: true, sort: 'depth', needs: ['depth'],
    text: (get) => integer(get('depth')) },
  { id: 'qual', label: 'Quality', width: 95, isNumeric: true, sort: 'qual', needs: ['qual'],
    text: (get) => float(get('qual')) },
  { id: 'gnomad_af', label: 'gnomAD frequency', width: 155, isNumeric: true, sort: 'gnomad_af', needs: ['gnomad_af'],
    text: (get) => float(get('gnomad_af')) },
  { id: 'gnomad_hom', label: 'Homozygotes', width: 125, isNumeric: true, sort: 'gnomad_hom', needs: ['gnomad_hom'],
    text: (get) => integer(get('gnomad_hom')) },
  { id: 'phase', label: 'Phase set', width: 150, needs: ['phase_set', 'haplotype'], text: phase },
  { id: 'phenotypes', label: 'Phenotypes', width: 220, needs: ['phenotypes'], text: (get) => text(get('phenotypes')) },
]

/** Split into the columns to show, and those without any data in this file. */
export function chooseColumns(columnsWithData: readonly string[]): { shown: Column[]; hidden: Column[] } {
  const hasData = ({ needs }: Column) => needs.length === 0 || needs.some((name) => columnsWithData.includes(name))
  return { shown: COLUMNS.filter(hasData), hidden: COLUMNS.filter((column) => !hasData(column)) }
}

export function makeGetter(row: Row, positions: ReadonlyMap<string, number>): Getter {
  return (name) => row[positions.get(name) ?? -1] ?? null
}
