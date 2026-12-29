/** Where a tooltip goes, in pixels of the window. */

export interface Box {
  left: number
  top: number
  width: number
  height: number
}

export interface Size {
  width: number
  height: number
}

const GAP = 6
const MARGIN = 8

function between(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(high, value))
}

/** Below the anchor, else above, else beside it, and never on top of it. `maxHeight` is the space there is. */
export function placeBeside(anchor: Box, size: Size, view: Size): { left: number; top: number; maxHeight: number } {
  const left = between(anchor.left, MARGIN, Math.max(MARGIN, view.width - size.width - MARGIN))
  const bottom = anchor.top + anchor.height
  const below = view.height - MARGIN - (bottom + GAP)
  const above = anchor.top - GAP - MARGIN
  if (size.height <= below) return { left, top: bottom + GAP, maxHeight: below }
  if (size.height <= above) return { left, top: anchor.top - GAP - size.height, maxHeight: above }
  const top = between(anchor.top, MARGIN, Math.max(MARGIN, view.height - size.height - MARGIN))
  const maxHeight = view.height - 2 * MARGIN
  const right = anchor.left + anchor.width + GAP
  if (right + size.width + MARGIN <= view.width) return { left: right, top, maxHeight }
  if (anchor.left - GAP - size.width >= MARGIN) return { left: anchor.left - GAP - size.width, top, maxHeight }
  return below >= above ? { left, top: bottom + GAP, maxHeight: below } : { left, top: MARGIN, maxHeight: above }
}
