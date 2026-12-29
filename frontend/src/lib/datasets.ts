/** How datasets are described to the user, and which of their files are opened. */

import type { Analysis, Build, DatasetSummary, Flavor, FlavorSummary, IndexState } from './api'

export const ANALYSIS_LABELS: Record<Analysis, string> = {
  germline: 'Germline',
  somatic_tumor_normal: 'Somatic, tumor with normal',
  somatic_tumor_only: 'Somatic, tumor only',
}
export const FLAVOR_LABELS: Record<Flavor, string> = {
  raw: 'variants as called',
  annotated: 'annotated',
  prioritized: 'prioritized',
}
/** What is wrong with a file, for all states in which it is not simply ready. */
export const STATE_NOTES: Record<Exclude<IndexState, 'ready'>, string> = {
  stale: 'The file or its settings have changed since it was prepared for viewing, so the variants shown may be out ' +
    'of date. Your instructor can update it.',
  missing: 'Not prepared for viewing yet. Ask your instructor to index it.',
  incompatible: 'Prepared by another version of this program, or damaged. Ask your instructor to index it again.',
}

export function buildLabel(build: Build): string {
  return build === 'unknown' ? 'Genome build unknown' : build
}

export function canOpen(file: FlavorSummary): boolean {
  return file.index === 'ready' || file.index === 'stale'
}

/** The most preferred file that can be opened, if any. */
export function fileToOpen(dataset: DatasetSummary): FlavorSummary | null {
  return dataset.flavors.find(canOpen) ?? null
}
