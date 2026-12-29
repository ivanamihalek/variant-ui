/** The columns of the table: which data they need, and how they are written. */

import type { Row, Value } from '../api'
import { zygosity } from '../details/describe'
import { formatFloat, formatInteger, truncate } from '../format'
import type { TermId } from '../guidance/glossary'
import type { SortColumn } from './sorting'

/** Looks up a value of one row by the name of the column in the API. */
export type Getter = (name: string) => Value

export type ColumnId = 'location' | 'change' | 'gene' | 'cds_change' | 'protein_change' | 'depth' | 'vaf' | 'tumor_depth' |
  'tumor_vaf' | 'normal_depth' | 'normal_vaf' | 'qual' | 'genotype' | 'zygosity' | 'genotype_quality' | 'gnomad_af' |
  'gnomad_hom' | 'phase' | 'phenotypes'

export interface Column {
  id: ColumnId
  label: string
  /** the explanation in the glossary */
  term: TermId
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

/** All columns there are; modes.ts has the choice for each type of analysis. */
export const COLUMNS: readonly Column[] = [
  { id: 'location', label: 'Location', term: 'location', width: 165, sort: 'position', needs: [],
    text: (get) => `${text(get('contig'))}:${integer(get('pos'))}` },
  { id: 'change', label: 'REF>ALT', term: 'change', width: 145, needs: [],
    text: (get) => change(get, MAX_ALLELE_LENGTH), fullText: (get) => change(get, Infinity) },
  { id: 'gene', label: 'Gene', term: 'gene', width: 105, sort: 'gene', needs: ['gene'],
    text: (get) => text(get('gene')) },
  { id: 'cds_change', label: 'CDS change', term: 'cds_change', width: 140, needs: ['cds_change'],
    text: (get) => text(get('cds_change')) },
  { id: 'protein_change', label: 'Protein change', term: 'protein_change', width: 140, needs: ['protein_change'],
    text: (get) => text(get('protein_change')) },
  { id: 'depth', label: 'Depth', term: 'depth', width: 85, isNumeric: true, sort: 'depth', needs: ['depth'],
    text: (get) => integer(get('depth')) },
  { id: 'vaf', label: 'VAF', term: 'vaf', width: 80, isNumeric: true, sort: 'vaf', needs: ['vaf'],
    text: (get) => float(get('vaf')) },
  // the chosen sample is a tumor in these modes
  { id: 'tumor_depth', label: 'Tumor depth', term: 'tumor_depth', width: 125, isNumeric: true, sort: 'depth',
    needs: ['depth'], text: (get) => integer(get('depth')) },
  { id: 'tumor_vaf', label: 'Tumor VAF', term: 'tumor_vaf', width: 115, isNumeric: true, sort: 'vaf', needs: ['vaf'],
    text: (get) => float(get('vaf')) },
  { id: 'normal_depth', label: 'Normal depth', term: 'normal_depth', width: 115, isNumeric: true,
    needs: ['normal_depth'], text: (get) => integer(get('normal_depth')) },
  { id: 'normal_vaf', label: 'Normal VAF', term: 'normal_vaf', width: 105, isNumeric: true, needs: ['normal_vaf'],
    text: (get) => float(get('normal_vaf')) },
  { id: 'qual', label: 'Quality', term: 'quality', width: 95, isNumeric: true, sort: 'qual', needs: ['qual'],
    text: (get) => float(get('qual')) },
  { id: 'genotype', label: 'Genotype', term: 'genotype', width: 110, sort: 'genotype', needs: ['genotype'],
    text: (get) => text(get('genotype')) },
  { id: 'zygosity', label: 'Zygosity', term: 'zygosity', width: 115, needs: ['genotype'],
    text: (get) => zygosity(get('genotype')) },
  { id: 'genotype_quality', label: 'Genotype quality', term: 'genotype_quality', width: 150, isNumeric: true,
    sort: 'genotype_quality', needs: ['genotype_quality'], text: (get) => float(get('genotype_quality')) },
  { id: 'gnomad_af', label: 'gnomAD frequency', term: 'gnomad_af', width: 155, isNumeric: true, sort: 'gnomad_af',
    needs: ['gnomad_af'], text: (get) => float(get('gnomad_af')) },
  { id: 'gnomad_hom', label: 'Homozygotes', term: 'gnomad_hom', width: 125, isNumeric: true, sort: 'gnomad_hom',
    needs: ['gnomad_hom'], text: (get) => integer(get('gnomad_hom')) },
  { id: 'phase', label: 'Phase set', term: 'phase_set', width: 150, needs: ['phase_set', 'haplotype'], text: phase },
  { id: 'phenotypes', label: 'Phenotypes', term: 'phenotypes', width: 220, needs: ['phenotypes'],
    text: (get) => text(get('phenotypes')) },
]

/** Split into the columns to show, and those without any data in this file. */
export function chooseColumns(columns: readonly Column[],
                              columnsWithData: readonly string[]): { shown: Column[]; hidden: Column[] } {
  const hasData = ({ needs }: Column) => needs.length === 0 || needs.some((name) => columnsWithData.includes(name))
  return { shown: columns.filter(hasData), hidden: columns.filter((column) => !hasData(column)) }
}

export function makeGetter(row: Row, positions: ReadonlyMap<string, number>): Getter {
  return (name) => row[positions.get(name) ?? -1] ?? null
}
