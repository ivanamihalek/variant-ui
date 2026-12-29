/** What is shown for each type of analysis: columns, samples, and the filters at the start. */

import type { Analysis, IndexDetails } from './api'
import { NO_FILTERS, type Filters } from './filters/filters'
import type { TermId } from './guidance/glossary'
import { COLUMNS, type Column, type ColumnId } from './table/columns'

export interface Mode {
  term: TermId
  columns: ColumnId[]
  defaultFilters: Partial<Filters>
}

const START: ColumnId[] = ['location', 'change', 'gene', 'cds_change', 'protein_change']
const END: ColumnId[] = ['gnomad_af', 'gnomad_hom', 'phase', 'phenotypes']

export const MODES: Record<Analysis, Mode> = {
  germline: { term: 'mode_germline', defaultFilters: {},
              columns: [...START, 'depth', 'qual', 'genotype', 'zygosity', 'genotype_quality', ...END] },
  // calls that fail the filters are mostly errors in somatic data
  somatic_tumor_normal: { term: 'mode_tumor_normal', defaultFilters: { pass_only: true },
                          columns: [...START, 'tumor_depth', 'normal_depth', 'tumor_vaf', 'normal_vaf', 'qual', ...END] },
  somatic_tumor_only: { term: 'mode_tumor_only', defaultFilters: { pass_only: true },
                        columns: [...START, 'tumor_depth', 'tumor_vaf', 'qual', ...END] },
}

type FileDetails = Pick<IndexDetails, 'analysis' | 'samples' | 'columns_with_data'>

/** The tumor columns have the chosen sample, so their names would be wrong if it is not known to be a tumor. */
export function modeColumns({ analysis, samples }: Pick<FileDetails, 'analysis' | 'samples'>): Column[] {
  const hasTumor = samples.some(({ role }) => role === 'tumor')
  const plain: Partial<Record<ColumnId, ColumnId>> = hasTumor ? {} : { tumor_depth: 'depth', tumor_vaf: 'vaf' }
  return MODES[analysis].columns.map((id) => COLUMNS.find((column) => column.id === (plain[id] ?? id))!)
}

/** API columns with data, including those of the normal sample, which the server does not list. */
export function columnsWithData({ samples, columns_with_data }: FileDetails): string[] {
  const hasNormal = samples.some(({ role }) => role === 'normal')
  const normal = hasNormal ? ['depth', 'vaf'].filter((name) => columns_with_data.includes(name)) : []
  return [...columns_with_data, ...normal.map((name) => `normal_${name}`)]
}

/** The samples to choose from. In somatic data these are the tumors, as the normal has its own columns. */
export function selectableSamples({ analysis, samples }: Pick<FileDetails, 'analysis' | 'samples'>): string[] {
  const tumors = analysis === 'germline' ? [] : samples.filter(({ role }) => role === 'tumor')
  return (tumors.length > 0 ? tumors : samples).map(({ name }) => name)
}

export function defaultFilters({ analysis, columns_with_data }: FileDetails): Filters {
  const filters = { ...NO_FILTERS, ...MODES[analysis].defaultFilters }
  // without any filter values in the file, nothing would be left
  return { ...filters, pass_only: filters.pass_only && columns_with_data.includes('filter') }
}
