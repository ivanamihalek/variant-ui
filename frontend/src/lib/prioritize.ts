/** What the prioritize button shows and does. */

import type { DatasetSummary, Flavor } from './api'
import { canOpen } from './datasets'
import type { TermId } from './guidance/glossary'

export interface PrioritizeState {
  isOn: boolean
  /** the file to change to, or null if the button is disabled */
  target: Flavor | null
  explanation: TermId
}

export function prioritizeState({ flavors }: Pick<DatasetSummary, 'flavors'>, shown: Flavor): PrioritizeState {
  const isOn = shown === 'prioritized'
  const others = flavors.filter(({ flavor }) => (flavor === 'prioritized') !== isOn)
  if (others.length === 0) return { isOn, target: null, explanation: isOn ? 'prioritize_only' : 'prioritize_missing' }
  // the most preferred one comes first
  const target = others.find(canOpen)?.flavor ?? null
  if (target === null) return { isOn, target, explanation: 'prioritize_not_ready' }
  return { isOn, target, explanation: isOn ? 'prioritize_on' : 'prioritize_off' }
}
