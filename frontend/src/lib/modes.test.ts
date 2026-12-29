import { expect, test } from 'vitest'
import type { Analysis, Flavor, FlavorSummary, IndexState } from './api'
import { columnsWithData, defaultFilters, modeColumns, selectableSamples } from './modes'
import { prioritizeState } from './prioritize'
import { chooseColumns } from './table/columns'

const DATA = ['pos', 'ref', 'alt', 'qual', 'filter', 'genotype', 'depth', 'vaf', 'genotype_quality']
const file = (analysis: Analysis, roles: (string | null)[]) => ({
  analysis, samples: roles.map((role, i) => ({ name: `S${i}`, role })), columns_with_data: DATA })
const shown = (details: ReturnType<typeof file>) =>
  chooseColumns(modeColumns(details), columnsWithData(details)).shown.map(({ id }) => id).slice(2)

test('columns of each mode', () => {
  expect(shown(file('germline', ['germline']))).toEqual(['depth', 'qual', 'genotype', 'zygosity', 'genotype_quality'])
  expect(shown(file('somatic_tumor_normal', ['normal', 'tumor']))).toEqual(
    ['tumor_depth', 'normal_depth', 'tumor_vaf', 'normal_vaf', 'qual'])
  expect(shown(file('somatic_tumor_only', ['tumor']))).toEqual(['tumor_depth', 'tumor_vaf', 'qual'])
})

test('nothing is called a tumor or normal if that is not known', () => {
  expect(shown(file('somatic_tumor_normal', [null, null]))).toEqual(['depth', 'vaf', 'qual'])
})

test('samples to choose from', () => {
  expect(selectableSamples(file('germline', ['germline', 'germline']))).toEqual(['S0', 'S1'])
  expect(selectableSamples(file('somatic_tumor_normal', ['normal', 'tumor']))).toEqual(['S1'])
  expect(selectableSamples(file('somatic_tumor_normal', [null, null]))).toEqual(['S0', 'S1'])
})

test('filters at the start', () => {
  expect(defaultFilters(file('germline', [])).pass_only).toBe(false)
  expect(defaultFilters(file('somatic_tumor_only', ['tumor'])).pass_only).toBe(true)
  expect(defaultFilters({ ...file('somatic_tumor_only', ['tumor']), columns_with_data: [] }).pass_only).toBe(false)
})

const flavors = (names: Flavor[], states: Partial<Record<Flavor, IndexState>> = {}): FlavorSummary[] =>
  names.map((flavor) => ({ flavor, build: 'GRCh38', index: states[flavor] ?? 'ready', fingerprint: 'f' }))

// the first one is the file that opens
test.each<[Flavor[], boolean, Flavor | null, string]>([
  [['prioritized', 'annotated', 'raw'], true, 'annotated', 'prioritize_on'],
  [['prioritized', 'annotated'], true, 'annotated', 'prioritize_on'],
  [['prioritized', 'raw'], true, 'raw', 'prioritize_on'],
  [['prioritized'], true, null, 'prioritize_only'],
  [['annotated', 'raw'], false, null, 'prioritize_missing'],
  [['annotated'], false, null, 'prioritize_missing'],
  [['raw'], false, null, 'prioritize_missing'],
])('the button for %j', (names, isOn, target, explanation) => {
  expect(prioritizeState({ flavors: flavors(names) }, names[0]!)).toEqual({ isOn, target, explanation })
  if (target) {
    expect(prioritizeState({ flavors: flavors(names) }, target)).toEqual(
      { isOn: false, target: 'prioritized', explanation: 'prioritize_off' })
  }
})

test('the button avoids files without an index', () => {
  const all: Flavor[] = ['prioritized', 'annotated', 'raw']
  expect(prioritizeState({ flavors: flavors(all, { annotated: 'missing' }) }, 'prioritized').target).toBe('raw')
  expect(prioritizeState({ flavors: flavors(all, { prioritized: 'missing' }) }, 'annotated')).toEqual(
    { isOn: false, target: null, explanation: 'prioritize_not_ready' })
})
