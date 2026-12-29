import { expect, test } from 'vitest'
import type { DatasetSummary, Flavor, IndexState } from './api'
import { fileToOpen } from './datasets'

function dataset(...files: [Flavor, IndexState][]): DatasetSummary {
  const flavors = files.map(([flavor, index]) => ({ flavor, index, build: 'GRCh38' as const, fingerprint: null }))
  return { base: 'x', title: 'x', description: '', build: 'GRCh38', analysis: 'germline', flavors,
           preferred: files[0]![0], unprioritized: null }
}

test('opens the most preferred file that can be opened', () => {
  expect(fileToOpen(dataset(['prioritized', 'ready'], ['raw', 'ready']))?.flavor).toBe('prioritized')
  expect(fileToOpen(dataset(['prioritized', 'stale'], ['raw', 'ready']))?.flavor).toBe('prioritized')
  expect(fileToOpen(dataset(['prioritized', 'missing'], ['raw', 'ready']))?.flavor).toBe('raw')
  expect(fileToOpen(dataset(['annotated', 'incompatible'], ['raw', 'missing']))).toBeNull()
})
