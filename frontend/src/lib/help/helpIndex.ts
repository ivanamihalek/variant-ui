/** The topics of the user guide, and which of them explains what. The texts are in helpTexts.ts, loaded when needed. */

import type { Analysis } from '../api'
import type { TermId } from '../guidance/glossary'

/** In the order of the list. Each is a file in docs/user/, except for the glossary, which is made from glossary.json. */
export const TOPICS = ['index', 'choosing_a_dataset', 'variant_table', 'variant_details', 'gene_view', 'germline',
                       'somatic', 'phasing', 'quality_and_depth', 'limitations', 'glossary'] as const
export type TopicId = (typeof TOPICS)[number]

export interface HelpPlace {
  topic: TopicId
  /** a heading of the topic, or a term of the glossary; null for the top */
  anchor: string | null
}

/** null if the address is not one of a topic. */
export function parsePlace({ pathname, hash }: Pick<URL, 'pathname' | 'hash'>): HelpPlace | null {
  const name = pathname === '/help' ? 'index' : /^\/help\/(\w+)$/.exec(pathname)?.[1]
  const topic = TOPICS.find((known) => known === name)
  return topic ? { topic, anchor: /^#([\w-]+)$/.exec(hash)?.[1] ?? null } : null
}

export function formatPlace({ topic, anchor }: HelpPlace): string {
  return `/help/${topic}${anchor === null ? '' : `#${anchor}`}`
}

const ANALYSIS_TOPICS: Record<Analysis, HelpPlace> = {
  germline: { topic: 'germline', anchor: null },
  somatic_tumor_normal: { topic: 'somatic', anchor: null },
  somatic_tumor_only: { topic: 'somatic', anchor: 'tumor-only' },
}

export interface Screen {
  page: 'datasets' | 'variants' | 'gene' | 'help' | 'unknown'
  /** null as long as it is not known */
  analysis: Analysis | null
  hasDetails: boolean
}

/** What to show when help is opened. */
export function placeFor({ page, analysis, hasDetails }: Screen): HelpPlace {
  if (page === 'datasets') return { topic: 'choosing_a_dataset', anchor: null }
  if (page === 'gene') return { topic: 'gene_view', anchor: null }
  if (page !== 'variants') return { topic: 'index', anchor: null }
  if (hasDetails) return { topic: 'variant_details', anchor: null }
  return analysis === null ? { topic: 'variant_table', anchor: null } : ANALYSIS_TOPICS[analysis]
}

/** Where "Learn more" leads. The compiler demands an entry for every term of the glossary. */
const TERM_PLACES: Record<TermId, TopicId | `${TopicId}#${string}`> = {
  location: 'variant_table#columns',
  change: 'variant_table#columns',
  variant_type: 'variant_table#types-of-variants',
  gene: 'variant_details#gene-and-transcript',
  transcript: 'variant_details#gene-and-transcript',
  cds_change: 'variant_details#gene-and-transcript',
  protein_change: 'variant_details#gene-and-transcript',
  protein_accession: 'variant_details#gene-and-transcript',
  consequence: 'variant_details#consequence-and-impact',
  impact: 'variant_details#consequence-and-impact',
  exon: 'gene_view#exons-introns-and-strand',
  intron: 'gene_view#exons-introns-and-strand',
  coding_region: 'gene_view#exons-introns-and-strand',
  strand: 'gene_view#exons-introns-and-strand',
  gene_scale: 'gene_view#scale',
  transcript_version: 'gene_view#which-transcript-is-drawn',
  depth: 'quality_and_depth#depth',
  ref_alt_depth: 'quality_and_depth#depth',
  quality: 'quality_and_depth#quality',
  filter: 'quality_and_depth#filter',
  genotype: 'germline#genotype-and-zygosity',
  zygosity: 'germline#genotype-and-zygosity',
  genotype_quality: 'quality_and_depth#genotype-quality',
  vaf: 'quality_and_depth#vaf',
  tumor_depth: 'quality_and_depth#depth',
  tumor_vaf: 'somatic#tumor-vaf',
  normal_depth: 'somatic#tumor-with-normal',
  normal_vaf: 'somatic#tumor-with-normal',
  gnomad_af: 'variant_details#population-frequency',
  gnomad_hom: 'variant_details#population-frequency',
  phase_set: 'phasing#phase-set-and-haplotype',
  haplotype: 'phasing#phase-set-and-haplotype',
  phenotypes: 'variant_details#phenotypes',
  sorting: 'variant_table#sorting',
  evidence: 'quality_and_depth#reading-them-together',
  population_frequency: 'variant_details#population-frequency',
  phasing: 'phasing',
  calls_per_sample: 'variant_details#evidence',
  external_links: 'variant_details#links',
  sample: 'variant_table#choosing-a-sample',
  sample_role: 'somatic#tumor-with-normal',
  mode_germline: 'germline',
  mode_tumor_normal: 'somatic#tumor-with-normal',
  mode_tumor_only: 'somatic#tumor-only',
  build: 'choosing_a_dataset#genome-build',
  build_unknown: 'choosing_a_dataset#genome-build',
  file: 'choosing_a_dataset#the-files-of-a-dataset',
  prioritize_on: 'variant_table#prioritization',
  prioritize_off: 'variant_table#prioritization',
  prioritize_missing: 'variant_table#prioritization',
  prioritize_only: 'variant_table#prioritization',
  prioritize_not_ready: 'choosing_a_dataset#datasets-that-cannot-be-opened',
  skipped: 'limitations#variants-that-are-not-shown',
  skipped_long_indel: 'limitations#variants-that-are-not-shown',
  filter_gene: 'variant_table#filters',
  filter_region: 'variant_table#filters',
  filter_impact: 'variant_table#filters',
  filter_type: 'variant_table#types-of-variants',
  filter_pass: 'quality_and_depth#filter',
  filter_depth: 'quality_and_depth#depth',
  filter_quality: 'quality_and_depth#quality',
  filter_vaf: 'quality_and_depth#vaf',
  filter_gnomad: 'variant_table#filtering-by-frequency',
  filter_missing_af: 'variant_table#filtering-by-frequency',
  matching: 'variant_table#when-a-search-takes-long',
}

export function placeOfTerm(term: TermId): HelpPlace {
  const [topic, anchor] = TERM_PLACES[term].split('#') as [TopicId, string?]
  return { topic, anchor: anchor ?? null }
}

/** Whether a typed character goes into this element. */
export function acceptsText(element: Element | null): boolean {
  return element?.matches('textarea, [contenteditable], ' +
    'input:not([type="checkbox"], [type="radio"], [type="range"], [type="button"], [type="submit"])') ?? false
}
