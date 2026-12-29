import { describe, expect, test } from 'vitest'
import { affectedBases, groupMarks, layoutGene, MARGIN, placeOf, placeText, xOfVariant, type GeneVariant,
         type Transcript } from './geneLayout'

const WIDTH = 1000
const forward: Transcript = { strand: '+', start: 1001, end: 9000, exons: [[1001, 1200], [3001, 3100], [8001, 9000]],
                              coding: [[1101, 1200], [3001, 3100], [8001, 8200]] }
const reverse: Transcript = { ...forward, strand: '-' }
const single: Transcript = { strand: '+', start: 501, end: 900, exons: [[501, 900]], coding: [] }
const many: Transcript = { strand: '-', start: 1, end: 400000,
                           exons: Array.from({ length: 400 }, (_, i) => [i * 1000 + 1, i * 1000 + (i === 399 ? 1000 : 100)]), coding: [] }
const at = (pos: number, ref = 'A', alt = 'C') => affectedBases(pos, ref, alt)
const where = (transcript: Transcript, ...change: Parameters<typeof at>) => placeOf(transcript, at(...change))

test('the changed bases', () => {
  expect(at(10)).toEqual({ first: 10, last: 10, isInsertion: false })
  expect(at(10, 'GTA', 'G')).toEqual({ first: 11, last: 12, isInsertion: false })
  expect(at(10, 'T', 'TA')).toEqual({ first: 10, last: 11, isInsertion: true })
  expect(at(10, 'AC', 'GT')).toEqual({ first: 10, last: 11, isInsertion: false })
  // a row of a site with several alleles
  expect(at(10, 'GTAA', 'GAA')).toEqual({ first: 11, last: 11, isInsertion: false })
})

describe('place in the transcript', () => {
  test('exons are numbered in the direction of the gene', () => {
    expect(where(forward, 1150)).toEqual({ kind: 'exon', number: 1, count: 3, part: 'coding', reachesOut: false })
    expect(where(reverse, 1150)).toMatchObject({ kind: 'exon', number: 3, part: 'coding' })
    expect(where(forward, 1050)).toMatchObject({ number: 1, part: '5_utr' })
    expect(where(reverse, 1050)).toMatchObject({ number: 3, part: '3_utr' })
    expect(where(reverse, 8500)).toMatchObject({ number: 1, part: '5_utr' })
    expect(where(single, 700)).toEqual({ kind: 'exon', number: 1, count: 1, part: 'noncoding', reachesOut: false })
  })
  test('introns', () => {
    expect(where(forward, 1201)).toEqual({ kind: 'intron', number: 1, count: 2, distance: 1 })
    expect(where(reverse, 3000)).toEqual({ kind: 'intron', number: 2, count: 2, distance: 1 })
    expect(where(forward, 5000)).toMatchObject({ number: 2, distance: 1900 })
    // deletes 2996 to 2998, and 1211 to 1213
    expect(where(forward, 2995, 'GTAC', 'G')).toMatchObject({ kind: 'intron', distance: 3 })
    expect(where(forward, 1210, 'GTAC', 'G')).toMatchObject({ kind: 'intron', distance: 11 })
  })
  test('at the ends of an exon', () => {
    expect(where(forward, 1200)).toMatchObject({ kind: 'exon', reachesOut: false })
    expect(where(forward, 1198, 'GTACC', 'G')).toMatchObject({ kind: 'exon', number: 1, reachesOut: true })
    expect(where(forward, 1200, 'G', 'GT')).toMatchObject({ kind: 'intron', distance: 1 })
    expect(where(forward, 3000, 'G', 'GT')).toMatchObject({ kind: 'intron', distance: 1 })
    expect(where(forward, 1199, 'G', 'GT')).toMatchObject({ kind: 'exon', reachesOut: false })
  })
  test('outside', () => {
    expect(where(forward, 1000)).toEqual({ kind: 'outside', side: 'before', distance: 1 })
    expect(where(reverse, 1000)).toEqual({ kind: 'outside', side: 'after', distance: 1 })
    expect(where(forward, 10000)).toEqual({ kind: 'outside', side: 'after', distance: 1000 })
    expect(where(forward, 9000, 'G', 'GT')).toEqual({ kind: 'outside', side: 'after', distance: 1 })
    // starts before the transcript, and removes its first base
    expect(where(forward, 998, 'GTAC', 'G')).toMatchObject({ kind: 'exon', number: 1, reachesOut: true })
  })
  test('in words', () => {
    expect(placeText(where(forward, 5000))).toBe('in intron 2 of 2, 1,900 bases from the nearest exon')
    expect(placeText(where(reverse, 9001))).toBe('outside the transcript, 1 base before its start')
    expect(placeText(where(forward, 3050))).toBe('in exon 2 of 3, in the part that codes for the protein')
  })
})

describe('layout', () => {
  test.each([[single, false], [single, true], [forward, false], [reverse, true], [many, false], [many, true]])(
    'stays in order and inside the picture: %#', (transcript, isTrueScale) => {
      const layout = layoutGene(transcript, WIDTH, isTrueScale)
      expect(layout.exons).toHaveLength(transcript.exons.length)
      expect(layout.exons[0]!.x).toBeCloseTo(MARGIN)
      let last = 0
      for (const [i, [start, end]] of transcript.exons.entries()) {
        const { x, width } = layout.exons[i]!
        for (const pos of [start, end]) {
          expect(layout.xOf(pos)).toBeGreaterThan(last)
          last = layout.xOf(pos)
          expect(last).toBeGreaterThan(x)
        }
        expect(width).toBeGreaterThan(0)
      }
      expect(last).toBeLessThan(WIDTH - MARGIN)
    })
  test('introns are shortened, and all equally wide', () => {
    const { exons, coding, xOf } = layoutGene(forward, WIDTH, false)
    const gaps = [exons[1]!.x - exons[0]!.x - exons[0]!.width, exons[2]!.x - exons[1]!.x - exons[1]!.width]
    expect(gaps[0]).toBeCloseTo(40)
    expect(gaps[1]).toBeCloseTo(40)
    expect(exons[2]!.width).toBeGreaterThan(4 * exons[0]!.width)
    // the coding part of the first exon is its second half
    expect(coding[0]!.width).toBeCloseTo(exons[0]!.width / 2)
    expect(xOf(2000)).toBeGreaterThan(exons[0]!.x + exons[0]!.width)
    expect(xOf(2000)).toBeLessThan(exons[1]!.x)
  })
  test('true scale', () => {
    const { exons, xOf } = layoutGene(forward, WIDTH, true)
    const inner = WIDTH - 2 * MARGIN
    expect(exons[2]!.width).toBeCloseTo(inner / 8)
    expect(xOf(5000) - xOf(4000)).toBeCloseTo(inner / 8)
  })
  test('the picture is the same for both strands, except for the numbers', () => {
    const [a, b] = [layoutGene(forward, WIDTH, false), layoutGene(reverse, WIDTH, false)]
    expect(a.exons.map(({ x }) => x)).toEqual(b.exons.map(({ x }) => x))
    expect(a.exons.map(({ number }) => number)).toEqual([1, 2, 3])
    expect(b.exons.map(({ number }) => number)).toEqual([3, 2, 1])
  })
  test('exons side by side have no intron between them', () => {
    const { exons } = layoutGene({ ...single, exons: [[501, 600], [601, 900]] }, WIDTH, false)
    expect(exons[1]!.x).toBeCloseTo(exons[0]!.x + exons[0]!.width)
  })
  test('variants outside are in the margins, and those at an end inside', () => {
    const layout = layoutGene(forward, WIDTH, false)
    expect(xOfVariant(forward, layout, at(1000))).toBe(MARGIN / 2)
    expect(xOfVariant(forward, layout, at(99999))).toBe(WIDTH - MARGIN / 2)
    expect(xOfVariant(forward, layout, at(990, 'GTACCGTTACGT', 'G'))).toBeGreaterThan(MARGIN)
  })
  test('marks that would cover each other are joined', () => {
    const variant = (id: number, pos: number, impact: string | null): GeneVariant => ({ id, name: String(id), impact, affected: at(pos) })
    const variants = [variant(1, 5000, 'LOW'), variant(2, 5001, 'LOW'), variant(3, 5001, 'HIGH'), variant(4, 8500, null)]
    const marks = groupMarks(forward, layoutGene(forward, WIDTH, false), variants)
    expect(marks.map((mark) => mark.variants.map(({ id }) => id))).toEqual([[1, 2], [3], [4]])
  })
})
