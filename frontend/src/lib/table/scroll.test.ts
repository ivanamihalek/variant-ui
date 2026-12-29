import { describe, expect, test } from 'vitest'
import { MAX_DOM_HEIGHT, ROW_HEIGHT, ScrollMap } from './scroll'

const VIEW = 700
const COUNTS = [0, 1, 1000, 5_000_000, 50_000_000]
const LARGE = [5_000_000, 50_000_000]

describe.each(COUNTS)('%d rows', (count) => {
  const map = new ScrollMap(count, VIEW)

  test('both ends are reachable by the scrollbar', () => {
    expect(map.fromDom(0)).toBe(0)
    expect(map.fromDom(map.maxDomTop)).toBe(map.maxTop)
    // browsers round scrollTop
    expect(map.fromDom(Math.floor(map.maxDomTop - 0.5))).toBe(map.maxTop)
    expect(map.visibleRows(0).first).toBe(0)
    expect(map.visibleRows(map.maxTop).last).toBe(count - 1)
  })

  test('the element is never too high', () => {
    expect(map.domHeight).toBeLessThanOrEqual(MAX_DOM_HEIGHT)
    expect(map.toDom(map.maxTop)).toBe(map.maxDomTop)
    expect(map.toDom(Infinity)).toBe(map.maxDomTop)
  })

  test('the first, middle and last row can be brought into view', () => {
    if (count === 0) return
    for (const index of [0, Math.floor(count / 2), count - 1]) {
      const { first, last } = map.visibleRows(map.topOfRow(index))
      expect(first).toBeLessThanOrEqual(index)
      expect(last).toBeGreaterThanOrEqual(index)
    }
  })
})

test('no rows are visible in an empty table', () => {
  expect(new ScrollMap(0, VIEW).visibleRows(0)).toEqual({ first: 0, last: -1 })
})

test('a small table scrolls pixel by pixel', () => {
  const map = new ScrollMap(1000, VIEW)
  expect(map.isScaled).toBe(false)
  expect(map.afterDomScroll(0, 0, 123)).toBe(123)
  expect(map.afterDomScroll(123, 123, 20000)).toBe(20000)
})

describe.each(LARGE)('%d rows, scaled', (count) => {
  const map = new ScrollMap(count, VIEW)

  test('positions survive the way to the scrollbar and back', () => {
    for (const share of [0.1, 0.37, 0.5, 0.93]) {
      const top = map.maxTop * share
      expect(map.fromDom(map.toDom(top))).toBeCloseTo(top, 3)
    }
  })

  test('dragging jumps in proportion', () => {
    const top = map.afterDomScroll(0, 0, map.maxDomTop / 2)
    expect(top).toBeCloseTo(map.maxTop / 2, 3)
  })

  test('the smallest drag is a jump, not a step', () => {
    // one pixel of the scrollbar, on a screen with two pixels per CSS pixel
    const drag = map.maxDomTop / VIEW / 2
    const from = map.maxDomTop / 2
    expect(map.afterDomScroll(map.fromDom(from), from, from + drag)).toBeCloseTo(map.fromDom(from + drag), 3)
  })

  test('small steps after a jump are exact', () => {
    let domTop = map.maxDomTop / 3
    let top = map.afterDomScroll(0, 0, domTop)
    const start = top
    for (let i = 0; i < 100; i++) {
      top = map.afterDomScroll(top, domTop, domTop + 28)
      domTop += 28
    }
    expect(top - start).toBeCloseTo(100 * ROW_HEIGHT, 3)
    expect(map.visibleRows(top).first).toBeGreaterThanOrEqual(map.visibleRows(start).first + 99)
  })

  test('single rows can be told apart at the end', () => {
    const { first } = map.visibleRows(map.maxTop)
    expect(map.visibleRows(map.maxTop - ROW_HEIGHT).first).toBe(first - 1)
  })

  test('the ends of the scrollbar are always the ends of the table', () => {
    expect(map.afterDomScroll(5000, 10, 0)).toBe(0)
    expect(map.afterDomScroll(map.maxTop - 5000, map.maxDomTop - 10, map.maxDomTop)).toBe(map.maxTop)
  })
})

test('reveal moves no further than necessary', () => {
  const map = new ScrollMap(1000, VIEW)
  expect(map.reveal(280, 12)).toBe(280)
  expect(map.reveal(280, 5)).toBe(140)
  expect(map.reveal(0, 25)).toBe(28)
  expect(map.reveal(0, 999)).toBe(map.maxTop)
})
