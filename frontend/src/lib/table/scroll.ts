/** Scroll arithmetic, without the DOM.
 *
 * `top` is the exact position in the full height of all rows, in pixels. `domTop` is the `scrollTop` of the element.
 * They are equal unless the rows are higher than browsers allow. Then the element has a limited height, and `domTop` is
 * only in proportion to `top`.
 */

export const ROW_HEIGHT = 28
/** Firefox stops at about 17.8 million pixels, less if the page is zoomed. */
export const MAX_DOM_HEIGHT = 8_000_000

export interface RowRange {
  first: number
  /** included; -1 if there are no rows */
  last: number
}

function limit(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(high, value))
}

export class ScrollMap {
  /** height for the element that is scrolled */
  readonly domHeight: number
  readonly maxTop: number
  readonly maxDomTop: number
  readonly isScaled: boolean

  constructor(readonly rowCount: number, readonly viewHeight: number, readonly rowHeight: number = ROW_HEIGHT,
              maxDomHeight: number = MAX_DOM_HEIGHT) {
    const height = rowCount * rowHeight
    this.domHeight = Math.min(height, maxDomHeight)
    this.maxTop = Math.max(0, height - viewHeight)
    this.maxDomTop = Math.max(0, this.domHeight - viewHeight)
    this.isScaled = height > maxDomHeight
  }

  clamp(top: number): number {
    return limit(top, 0, this.maxTop)
  }

  toDom(top: number): number {
    return this.isScaled ? (this.clamp(top) / this.maxTop) * this.maxDomTop : this.clamp(top)
  }

  fromDom(domTop: number): number {
    // browsers round, so the end may be missed by a fraction of a pixel
    if (domTop >= this.maxDomTop - 1) return this.maxTop
    return this.clamp(this.isScaled ? (domTop / this.maxDomTop) * this.maxTop : domTop)
  }

  /** The new `top` after the browser has moved the element from one `domTop` to another.
   *
   * Dragging the scrollbar by one pixel of the screen moves a scaled element by thousands. Smaller steps come from
   * other sources, such as a touch screen, and are taken as exact pixels.
   */
  afterDomScroll(top: number, fromDomTop: number, toDomTop: number): number {
    if (!this.isScaled || toDomTop <= 0 || toDomTop >= this.maxDomTop - 1) return this.fromDom(toDomTop)
    const step = toDomTop - fromDomTop
    const largestStep = this.maxDomTop / (4 * Math.max(1, this.viewHeight))
    return Math.abs(step) <= largestStep ? this.clamp(top + step) : this.fromDom(toDomTop)
  }

  /** Rows that are at least partly visible. */
  visibleRows(top: number): RowRange {
    if (this.rowCount === 0) return { first: 0, last: -1 }
    const first = limit(Math.floor(top / this.rowHeight), 0, this.rowCount - 1)
    const last = limit(Math.ceil((top + this.viewHeight) / this.rowHeight) - 1, first, this.rowCount - 1)
    return { first, last }
  }

  /** Whole rows in one screen. */
  get rowsPerPage(): number {
    return Math.max(1, Math.floor(this.viewHeight / this.rowHeight))
  }

  topOfRow(index: number): number {
    return this.clamp(index * this.rowHeight)
  }

  /** The nearest position in which the whole row is visible. */
  reveal(top: number, index: number): number {
    const start = index * this.rowHeight
    return this.clamp(limit(top, start + this.rowHeight - this.viewHeight, start))
  }
}
