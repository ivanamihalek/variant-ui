/** Where a variant falls in a transcript, and where everything goes in the picture. */

import type { GeneModel } from '../api'
import { formatInteger } from '../format'
import { trimAlleles } from '../details/links'

export type Transcript = Pick<GeneModel, 'strand' | 'start' | 'end' | 'exons' | 'coding'>

/** The bases that a variant changes. For an insertion, the two between which it lies. */
export interface Affected {
  first: number
  last: number
  isInsertion: boolean
}

export type Part = 'coding' | '5_utr' | '3_utr' | 'noncoding'
/** Exons and introns are numbered in the direction in which the gene is read. */
export type Place =
  | { kind: 'exon'; number: number; count: number; part: Part; reachesOut: boolean }
  | { kind: 'intron'; number: number; count: number; distance: number }
  | { kind: 'outside'; side: 'before' | 'after'; distance: number }

export function affectedBases(pos: number, ref: string, alt: string): Affected {
  const short = trimAlleles(pos, ref.toUpperCase(), alt.toUpperCase())
  const hasAnchor = short.ref.length !== short.alt.length && short.ref[0] === short.alt[0]
  if (hasAnchor && short.ref.length === 1) return { first: short.pos, last: short.pos + 1, isInsertion: true }
  return { first: short.pos + (hasAnchor ? 1 : 0), last: short.pos + short.ref.length - 1, isInsertion: false }
}

function overlaps([start, end]: [number, number], { first, last, isInsertion }: Affected): boolean {
  // an insertion right beside an exon is not in it
  return isInsertion ? first >= start && last <= end : first <= end && last >= start
}

/** Whether any of the changed bases are between the ends of the transcript. */
export function isInside({ start, end }: Transcript, affected: Affected): boolean {
  return overlaps([start, end], affected)
}

function partOf({ strand, coding }: Transcript, affected: Affected): Part {
  if (coding.length === 0) return 'noncoding'
  if (coding.some((range) => overlaps(range, affected))) return 'coding'
  return (affected.first < coding[0]![0]) === (strand === '+') ? '5_utr' : '3_utr'
}

export function placeOf(transcript: Transcript, affected: Affected): Place {
  const { strand, start, end, exons } = transcript
  const { first, last, isInsertion } = affected
  const numbered = (index: number, count: number) => (strand === '+' ? index + 1 : count - index)
  if (!isInside(transcript, affected)) {
    const isLeft = first < start
    const distance = isLeft ? start - (isInsertion ? first : last) : (isInsertion ? last : first) - end
    return { kind: 'outside', side: isLeft === (strand === '+') ? 'before' : 'after', distance }
  }
  const touched = exons.flatMap((exon, index) => (overlaps(exon, affected) ? [index] : []))
  if (touched.length > 0) {
    const index = strand === '+' ? touched[0]! : touched.at(-1)!
    const [exonStart, exonEnd] = exons[index]!
    return { kind: 'exon', number: numbered(index, exons.length), count: exons.length, part: partOf(transcript, affected),
             reachesOut: first < exonStart || last > exonEnd }
  }
  // the intron after the last exon that ends before the variant
  const index = Math.max(0, exons.findLastIndex(([, exonEnd]) => exonEnd < last))
  const next = exons[index + 1]
  const [nearLeft, nearRight] = isInsertion ? [last, first] : [first, last]
  const distance = Math.min(nearLeft - exons[index]![1], next ? next[0] - nearRight : Infinity)
  return { kind: 'intron', number: numbered(index, exons.length - 1), count: exons.length - 1, distance }
}

const PART_TEXTS: Record<Part, string> = {
  coding: 'in the part that codes for the protein',
  '5_utr': 'in the untranslated part before the coding region (5′ UTR)',
  '3_utr': 'in the untranslated part after the coding region (3′ UTR)',
  noncoding: 'in a transcript that does not code for a protein',
}

function bases(count: number): string {
  return `${formatInteger(count)} base${count === 1 ? '' : 's'}`
}

/** To follow "The variant lies". */
export function placeText(place: Place): string {
  if (place.kind === 'exon') {
    const beyond = place.reachesOut ? ', and reaches beyond the end of the exon' : ''
    return `in exon ${place.number} of ${place.count}, ${PART_TEXTS[place.part]}${beyond}`
  }
  if (place.kind === 'intron') {
    return `in intron ${place.number} of ${place.count}, ${bases(place.distance)} from the nearest exon`
  }
  return `outside the transcript, ${bases(place.distance)} ${place.side === 'before' ? 'before its start' : 'after its end'}`
}

/** room at each side for the ends of the gene, and for variants outside */
export const MARGIN = 60
const WIDEST_INTRON = 40
/** all introns together, relative to the whole */
const INTRON_SHARE = 0.4
const NARROWEST_EXON = 3
const TRUE_SCALE_EXON = 1
const ARROW_DISTANCE = 60
const ARROW_ROOM = 12

export interface ExonBox {
  x: number
  width: number
  number: number
}

export interface GeneLayout {
  exons: ExonBox[]
  coding: { x: number; width: number }[]
  /** ends of the line on which the exons are */
  left: number
  right: number
  /** middles of the arrows that show the direction, on introns only */
  arrows: number[]
  /** The middle of a base. Those outside the transcript are in the middle of the margin. */
  xOf: (pos: number) => number
}

interface Segment {
  start: number
  end: number
  x: number
  width: number
  exon: number | null
}

/** Exons and introns in turn, without their places. */
function split({ start, end, exons }: Transcript): Segment[] {
  const segments: Segment[] = []
  let next = start
  const addGap = (last: number) => {
    if (last >= next) segments.push({ start: next, end: last, x: 0, width: 0, exon: null })
  }
  exons.forEach(([exonStart, exonEnd], index) => {
    addGap(exonStart - 1)
    // exons that overlap, as in a few odd genes, are cut
    const from = Math.max(exonStart, next)
    if (exonEnd < from) return
    segments.push({ start: from, end: exonEnd, x: 0, width: 0, exon: index })
    next = exonEnd + 1
  })
  addGap(end)
  return segments
}

function lengthOf({ start, end }: { start: number; end: number }): number {
  return end - start + 1
}

/** Positions ascend from left to right, on both strands, as in the table. */
export function layoutGene(transcript: Transcript, width: number, isTrueScale: boolean): GeneLayout {
  const { strand, start, end } = transcript
  const inner = Math.max(100, width - 2 * MARGIN)
  const segments = split(transcript)
  const exonParts = segments.filter(({ exon }) => exon !== null)
  const gapCount = segments.length - exonParts.length
  const gapWidth = gapCount > 0 ? Math.min(WIDEST_INTRON, (INTRON_SHARE * inner) / gapCount) : 0
  const exonSpace = inner - gapCount * gapWidth
  const narrowest = Math.min(NARROWEST_EXON, exonSpace / (2 * exonParts.length))
  const exonBases = exonParts.reduce((sum, part) => sum + lengthOf(part), 0)
  let x = MARGIN
  for (const segment of segments) {
    segment.x = x
    if (isTrueScale) segment.width = (inner * lengthOf(segment)) / (end - start + 1)
    else if (segment.exon === null) segment.width = gapWidth
    else segment.width = narrowest + ((exonSpace - exonParts.length * narrowest) * lengthOf(segment)) / exonBases
    x += segment.width
  }
  /** `part` is 0 for the left edge of a base, and 1 for its right edge */
  const locate = (pos: number, part: number): number => {
    const segment = segments.find((candidate) => Math.floor(pos) <= candidate.end) ?? segments.at(-1)!
    return segment.x + ((pos - segment.start + part) * segment.width) / lengthOf(segment)
  }
  const count = transcript.exons.length
  const arrows = segments.filter((segment) => segment.exon === null && segment.width >= ARROW_ROOM).flatMap((segment) => {
    const number = Math.max(1, Math.floor(segment.width / ARROW_DISTANCE))
    return Array.from({ length: number }, (_, i) => segment.x + (segment.width * (i + 0.5)) / number)
  })
  return {
    exons: exonParts.map((part) => ({ x: part.x, width: Math.max(TRUE_SCALE_EXON, part.width),
                                      number: strand === '+' ? part.exon! + 1 : count - part.exon! })),
    coding: transcript.coding.map(([from, to]) => {
      const left = locate(from, 0)
      return { x: left, width: Math.max(TRUE_SCALE_EXON, locate(to, 1) - left) }
    }),
    left: MARGIN,
    right: MARGIN + inner,
    arrows,
    xOf: (pos) => {
      if (pos < start) return MARGIN / 2
      if (pos > end) return MARGIN + inner + MARGIN / 2
      return locate(pos, 0.5)
    },
  }
}

/** The middle of a variant. If only a part of it is inside the transcript, it is shown at the end there. */
export function xOfVariant(transcript: Transcript, layout: GeneLayout, affected: Affected): number {
  const middle = (affected.first + affected.last) / 2
  const isIn = isInside(transcript, affected)
  return layout.xOf(isIn ? Math.min(transcript.end, Math.max(transcript.start, middle)) : middle)
}

export interface GeneVariant {
  id: number
  name: string
  impact: string | null
  affected: Affected
}

export interface Mark {
  x: number
  impact: string | null
  variants: GeneVariant[]
}

/** Variants of the same impact that would cover each other share a mark. */
export function groupMarks(transcript: Transcript, layout: GeneLayout, variants: GeneVariant[]): Mark[] {
  const marks = new Map<string, Mark>()
  for (const variant of variants) {
    const x = Math.round(xOfVariant(transcript, layout, variant.affected))
    const key = `${x} ${variant.impact}`
    const mark = marks.get(key)
    if (mark) mark.variants.push(variant)
    else marks.set(key, { x, impact: variant.impact, variants: [variant] })
  }
  return [...marks.values()]
}
