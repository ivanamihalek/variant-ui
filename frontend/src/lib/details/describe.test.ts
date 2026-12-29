import { expect, test } from 'vitest'
import { changesProtein, consequenceText, skippedText, summarize, zygosity } from './describe'

const VARIANT = { contig: 'chr2', pos: 217432707, ref: 'A', alt: 'C', type: 'snv', gene: 'FAKE1',
                  consequence: 'missense_variant&splice_region_variant' }

test('sums up a variant in one sentence', () => {
  expect(summarize(VARIANT)).toBe('The base A is replaced by C at chr2:217,432,707, in or near the gene FAKE1. ' +
    'It is predicted that it changes one amino acid of the protein.')
  const bare = { ...VARIANT, gene: null, consequence: null }
  expect(summarize({ ...bare, type: 'deletion', ref: 'GTA', alt: 'G' })).toBe('A deletion of 2 bases at chr2:217,432,707.')
  expect(summarize({ ...bare, type: 'insertion', alt: 'AT' })).toBe('An insertion of 1 base at chr2:217,432,707.')
  expect(summarize({ ...bare, type: 'mnv', ref: 'AC', alt: 'GT' })).toContain('A replacement of AC by GT')
})

test('consequences', () => expect(consequenceText(VARIANT.consequence)).toBe('missense variant, splice region variant'))

test.each([['0/1', 'heterozygous'], ['1|0', 'heterozygous'], ['1/2', 'heterozygous'], ['1/1', 'homozygous'],
           ['0/0', 'reference'], ['1', 'one copy'], ['./.', 'not called'], ['./1', 'partly called'], [null, '']])(
  'zygosity of %s', (genotype, expected) => expect(zygosity(genotype)).toBe(expected))

test('counts of what is not shown', () => {
  expect(skippedText({}, 10)).toBe('')
  expect(skippedText({ breakend: 1, long_indel: 1200, new_kind: 2 }, 10)).toBe(
    '1,200 larger variants (over 10 bases), 1 breakend, 2 new kind')
})

test.each<[string | null, string | null, boolean]>([
  ['missense_variant&splice_region_variant', null, true], ['conservative_inframe_deletion', null, true],
  ['synonymous_variant', 'p.Arg175=', false], ['intron_variant', null, false], [null, 'p.Arg175His', true],
  [null, 'p.(Arg175=)', false], [null, null, false],
])('whether %s, %s changes the protein', (consequence, change, expected) => {
  expect(changesProtein({ consequence, protein_change: change })).toBe(expected)
})
