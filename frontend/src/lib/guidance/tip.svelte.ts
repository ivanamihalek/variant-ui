/** Opens the tooltip, of which there is only one at a time. It is drawn by Tooltip.svelte. */

import type { Attachment } from 'svelte/attachments'
import { acceptsText } from '../help/helpIndex'
import type { TermId } from './glossary'

const HOVER_DELAY_MS = 350
/** time to move the mouse from the trigger into the tooltip */
const LEAVE_DELAY_MS = 200
/** Browsers report a lost focus while Svelte is removing the element, when no state may be changed. */
const NEXT_TASK_MS = 1
export const TOOLTIP_ID = 'tooltip'

interface OpenTip {
  anchor: Element
  terms: TermId[]
}

class TipState {
  open = $state.raw<OpenTip | null>(null)
  private timer: ReturnType<typeof setTimeout> | undefined
  private described: Element | null = null

  show(anchor: Element, terms: TermId[], delay = 0): void {
    clearTimeout(this.timer)
    if (this.open?.anchor === anchor) {
      // the focus may have moved to another field of the same group
      this.describe(anchor)
      return
    }
    this.timer = setTimeout(() => {
      this.describe(anchor)
      this.open = { anchor, terms }
    }, delay)
  }

  /** Called when the mouse enters the tooltip itself. */
  keep(): void {
    clearTimeout(this.timer)
  }

  hide(delay = 0): void {
    clearTimeout(this.timer)
    if (delay > 0) {
      this.timer = setTimeout(() => this.hide(), delay)
      return
    }
    this.close()
  }

  /** Close what is open, but not what is about to open: moving the focus may scroll the page. */
  close(): void {
    this.undescribe()
    this.open = null
  }

  /** Whether it was opened with the keyboard, which may scroll the page to the anchor. */
  get isFocused(): boolean {
    return this.open !== null && this.open.anchor.contains(document.activeElement)
  }

  /** The first term, if the keyboard opened it and typing does not go into a field. For the `?` key. */
  get termForKey(): TermId | null {
    return this.isFocused && !acceptsText(document.activeElement) ? this.open!.terms[0]! : null
  }

  leave(): void {
    this.hide(LEAVE_DELAY_MS)
  }

  /** The description belongs to what has the focus, which may be a field inside the anchor. */
  private describe(anchor: Element): void {
    this.undescribe()
    this.described = anchor.contains(document.activeElement) ? document.activeElement! : anchor
    this.described.setAttribute('aria-describedby', TOOLTIP_ID)
  }

  private undescribe(): void {
    this.described?.removeAttribute('aria-describedby')
    this.described = null
  }
}

export const tipState = new TipState()

/** `{@attach tip('depth')}` explains an element, or the field inside it, on hover and on keyboard focus. */
export function tip(...terms: TermId[]): Attachment<Element> {
  return (element) => {
    const enter = () => tipState.show(element, terms, HOVER_DELAY_MS)
    const leave = () => tipState.leave()
    const focus = (event: Event) => {
      if ((event.target as Element).matches(':focus-visible')) tipState.show(element, terms)
    }
    const blur = () => tipState.hide(NEXT_TASK_MS)
    // whoever has begun to type or click does not need it any more
    const use = () => tipState.hide()
    element.addEventListener('mouseenter', enter)
    element.addEventListener('mouseleave', leave)
    element.addEventListener('focusin', focus)
    element.addEventListener('focusout', blur)
    element.addEventListener('input', use)
    element.addEventListener('click', use)
    return () => {
      if (tipState.open?.anchor === element) tipState.hide(NEXT_TASK_MS)
      element.removeEventListener('mouseenter', enter)
      element.removeEventListener('mouseleave', leave)
      element.removeEventListener('focusin', focus)
      element.removeEventListener('focusout', blur)
      element.removeEventListener('input', use)
      element.removeEventListener('click', use)
    }
  }
}
