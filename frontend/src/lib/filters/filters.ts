/** The filters: their state, their place in the URL, and what is typed before it becomes a filter. */

import type { RowsQuery } from '../api'
import { formatFloat, formatInteger } from '../format'

export const IMPACTS = ['HIGH', 'MODERATE', 'LOW', 'MODIFIER'] as const
export type Impact = (typeof IMPACTS)[number]
export const TYPES = ['snv', 'mnv', 'insertion', 'deletion', 'delins'] as const
export type VariantType = (typeof TYPES)[number]
export const TYPE_LABELS: Record<VariantType, string> = {
  snv: 'SNV', mnv: 'MNV', insertion: 'insertion', deletion: 'deletion', delins: 'delins',
}

/** The names are those of the API. */
export interface Filters {
  gene: string | null
  region: string | null
  impact: Impact[]
  type: VariantType[]
  pass_only: boolean
  min_depth: number | null
  min_quality: number | null
  min_vaf: number | null
  max_gnomad_af: number | null
  include_missing_af: boolean
  /** only together with a region, as the same name may occur on several contigs */
  phase_set: string | null
}
export type FilterName = keyof Filters

export const NO_FILTERS: Readonly<Filters> = {
  gene: null, region: null, impact: [], type: [], pass_only: false, min_depth: null, min_quality: null, min_vaf: null,
  max_gnomad_af: null, include_missing_af: true, phase_set: null,
}
export const FILTER_NAMES = Object.keys(NO_FILTERS) as FilterName[]
/** steps, so that students often ask for the same view */
export const AF_STEPS = [0.05, 0.01, 0.001, 0.0001]
export const VAF_STEP = 0.05
export const FILTER_DELAY_MS = 500

/** In the order of the API, and without what has no effect, so that equal filters have equal URLs. */
export function normalizeFilters(filters: Filters): Filters {
  return {
    ...filters,
    impact: IMPACTS.filter((name) => filters.impact.includes(name)),
    type: TYPES.filter((name) => filters.type.includes(name)),
    include_missing_af: filters.include_missing_af || filters.max_gnomad_af === null,
    phase_set: filters.region === null ? null : filters.phase_set,
  }
}

/** Only what differs from no filters at all, as parameters of the API. */
export function toQuery(filters: Filters): RowsQuery {
  const normal = normalizeFilters(filters)
  return Object.fromEntries(FILTER_NAMES.filter((name) => String(normal[name] ?? '') !== String(NO_FILTERS[name] ?? ''))
    .map((name) => [name, normal[name]]))
}

export function isSameFilters(a: Filters, b: Filters): boolean {
  return JSON.stringify(toQuery(a)) === JSON.stringify(toQuery(b))
}

export function hasFilters(filters: Filters): boolean {
  return Object.keys(toQuery(filters)).length > 0
}

// --- URL ---

/** stands for no filters, where the analysis has some by default */
const NONE = 'none'

function parseNumber(text: string | null, max = Infinity): number | null {
  const value = text?.trim() ? Number(text) : NaN
  return Number.isFinite(value) && value >= 0 && value <= max ? value : null
}

/** null if the URL says nothing about filters. Values that make no sense are ignored. */
export function parseFilters(query: URLSearchParams): Filters | null {
  if (!query.has('filters') && !FILTER_NAMES.some((name) => query.has(name))) return null
  const depth = parseNumber(query.get('min_depth'))
  return normalizeFilters({
    gene: query.get('gene')?.trim() || null,
    region: query.get('region')?.trim() || null,
    impact: query.getAll('impact') as Impact[],
    type: query.getAll('type') as VariantType[],
    pass_only: query.get('pass_only') === 'true',
    min_depth: Number.isInteger(depth) ? depth : null,
    min_quality: parseNumber(query.get('min_quality')),
    min_vaf: parseNumber(query.get('min_vaf'), 1),
    max_gnomad_af: parseNumber(query.get('max_gnomad_af'), 1),
    include_missing_af: query.get('include_missing_af') !== 'false',
    phase_set: query.get('phase_set')?.trim() || null,
  })
}

export function writeFilters(filters: Filters, query: URLSearchParams): void {
  const entries = Object.entries(toQuery(filters))
  if (entries.length === 0) query.set('filters', NONE)
  for (const [name, value] of entries) {
    for (const item of Array.isArray(value) ? value : [value]) query.append(name, String(item))
  }
}

// --- chips ---

export interface Chip {
  name: FilterName
  label: string
  /** the filters that are left when the chip is removed */
  without: Filters
}

export function chipsOf(filters: Filters): Chip[] {
  const { gene, region, impact, type, pass_only, min_depth, min_quality, min_vaf, max_gnomad_af, include_missing_af,
          phase_set } = normalizeFilters(filters)
  const chips: Chip[] = []
  const add = (name: FilterName, label: string, change: Partial<Filters>) => {
    chips.push({ name, label, without: { ...filters, ...change } })
  }
  if (gene !== null) add('gene', `Gene ${gene}`, { gene: null })
  if (phase_set !== null) {
    add('phase_set', `Phase set ${phase_set} on ${region}`, { phase_set: null, region: null })
  } else if (region !== null) {
    add('region', `Region ${region}`, { region: null })
  }
  if (impact.length > 0) add('impact', `Impact ${impact.join(' or ')}`, { impact: [] })
  if (type.length > 0) add('type', `Type ${type.map((name) => TYPE_LABELS[name]).join(' or ')}`, { type: [] })
  if (pass_only) add('pass_only', 'PASS only', { pass_only: false })
  if (min_depth !== null) add('min_depth', `Depth at least ${formatInteger(min_depth)}`, { min_depth: null })
  if (min_quality !== null) add('min_quality', `Quality at least ${formatFloat(min_quality)}`, { min_quality: null })
  if (min_vaf !== null) add('min_vaf', `VAF at least ${formatFloat(min_vaf)}`, { min_vaf: null })
  if (max_gnomad_af !== null) {
    const missing = include_missing_af ? 'or unknown' : 'and known'
    const label = `gnomAD frequency at most ${formatFloat(max_gnomad_af)}, ${missing}`
    add('max_gnomad_af', label, { max_gnomad_af: null, include_missing_af: true })
  }
  return chips
}

// --- typing ---

/** The filters as they are in the fields, where a text may be unfinished. */
export interface Draft extends Omit<Filters, 'gene' | 'region' | 'min_depth' | 'min_quality'> {
  gene: string
  region: string
  min_depth: string
  min_quality: string
}
export type Problems = Partial<Record<FilterName, string>>

export function draftOf(filters: Filters): Draft {
  const { gene, region, min_depth, min_quality } = filters
  return { ...filters, impact: [...filters.impact], type: [...filters.type], gene: gene ?? '', region: region ?? '',
           min_depth: min_depth === null ? '' : String(min_depth),
           min_quality: min_quality === null ? '' : String(min_quality) }
}

const MAX_DEPTH = 2 ** 31 - 1
const REGION_HINT = 'Write a region like chr7, chr7:55000000 or chr7:55000000-55200000.'
/** the beginning of "chr7", or a range without its end */
const UNFINISHED_REGION = /^(c|ch|chr)$|[:,-]$/i
const RANGE = /:(\d+)-(\d+)$/

function readRegion(text: string): { value: string | null } | { problem: string } {
  const value = text.replace(/\s/g, '').replace(/,(?=\d)/g, '')
  if (UNFINISHED_REGION.test(value)) return { problem: REGION_HINT }
  const range = RANGE.exec(value)
  if (range && Number(range[1]) > Number(range[2])) return { problem: 'The start is after the end.' }
  return { value: value || null }
}

/** The filters, or null if a field has something unfinished or wrong, which must not be sent. */
export function readDraft(draft: Draft): { filters: Filters | null; problems: Problems } {
  const problems: Problems = {}
  const region = readRegion(draft.region)
  if ('problem' in region) problems.region = region.problem
  const min_depth = parseNumber(draft.min_depth.replace(/[\s,]/g, ''), MAX_DEPTH)
  if (draft.min_depth.trim() && !Number.isInteger(min_depth)) problems.min_depth = 'Write a whole number, such as 20.'
  const min_quality = parseNumber(draft.min_quality)
  if (draft.min_quality.trim() && min_quality === null) problems.min_quality = 'Write a number, such as 30.'
  if (Object.keys(problems).length > 0) return { filters: null, problems }
  const filters = normalizeFilters({ ...draft, gene: draft.gene.trim() || null, min_depth, min_quality,
                                     region: 'value' in region ? region.value : null })
  return { filters, problems }
}

/** Passes filters on after a pause without further changes, and only if they are other ones than before. */
export class FilterSender {
  private timer: ReturnType<typeof setTimeout> | undefined

  constructor(public sent: Filters, private readonly send: (filters: Filters) => void,
              private readonly delayMs = FILTER_DELAY_MS) {}

  /** null, for something unfinished, only stops what was about to be sent. */
  propose(filters: Filters | null): void {
    clearTimeout(this.timer)
    if (filters === null || isSameFilters(filters, this.sent)) return
    this.timer = setTimeout(() => {
      this.sent = filters
      this.send(filters)
    }, this.delayMs)
  }

  /** The filters were changed elsewhere, for example with a chip. */
  reset(filters: Filters): void {
    clearTimeout(this.timer)
    this.sent = filters
  }

  dispose(): void {
    clearTimeout(this.timer)
  }
}

/** The filter that the server complains about. Its texts start with the name of the parameter. */
export function filterProblem(message: string): { name: FilterName; text: string } | null {
  const match = /^(\w+)(?:\.\d+)?: (.+)$/s.exec(message)
  const name = FILTER_NAMES.find((known) => known === match?.[1])
  return name ? { name, text: match![2]! } : null
}
