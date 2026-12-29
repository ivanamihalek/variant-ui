<script lang="ts">
  import { formatPlace, placeOfTerm, type HelpPlace } from '../help/helpIndex'
  import { GLOSSARY } from './glossary'
  import { placeBeside } from './placement'
  import { TOOLTIP_ID, tipState } from './tip.svelte'

  let { onLearnMore }: { onLearnMore: (place: HelpPlace) => void } = $props()

  let box: HTMLDivElement
  const open = $derived(tipState.open)
  const place = $derived(open && placeOfTerm(open.terms[0]!))
  const hasKey = $derived(open !== null && tipState.termForKey !== null)

  $effect(() => {
    if (!open) {
      if (box.matches(':popover-open')) box.hidePopover()
      return
    }
    // in the top layer, so that no scrolling part of the page can cut it off
    if (!box.matches(':popover-open')) box.showPopover()
    moveTo(open.anchor)
  })

  function moveTo(anchor: Element): void {
    box.style.maxHeight = 'none'
    const { width, height } = box.getBoundingClientRect()
    const view = { width: document.documentElement.clientWidth, height: document.documentElement.clientHeight }
    const position = placeBeside(anchor.getBoundingClientRect(), { width, height }, view)
    box.style.left = `${position.left}px`
    box.style.top = `${position.top}px`
    box.style.maxHeight = `${position.maxHeight}px`
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Escape' || !open) return
    // the first Escape closes only the tooltip, and not also the panel
    event.stopPropagation()
    event.preventDefault()
    tipState.hide()
  }

  function onLink(event: MouseEvent): void {
    // other clicks open a new tab
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || !place) return
    event.preventDefault()
    const target = place
    tipState.hide()
    onLearnMore(target)
  }

  function onScroll(event: Event): void {
    if (!open || event.target === box) return
    const { top, bottom } = open.anchor.getBoundingClientRect()
    const isInWindow = bottom > 0 && top < document.documentElement.clientHeight
    if (tipState.isFocused && isInWindow) moveTo(open.anchor)
    else tipState.close()
  }
</script>

<svelte:window onkeydowncapture={onKeydown} onscrollcapture={onScroll} onresize={() => tipState.hide()} />

<div class="tooltip" id={TOOLTIP_ID} role="tooltip" popover="manual" bind:this={box}
     onmouseenter={() => tipState.keep()} onmouseleave={() => tipState.leave()}>
  {#if open}
    {#each open.terms as id (id)}
      {const entry = $derived(GLOSSARY[id])}
      <p><strong>{entry.term}.</strong> {entry.short}</p>
      <p class="muted">{entry.long}</p>
    {/each}
    {#if place}
      <!-- pressing the mouse button must not move the focus, which would close the tooltip before the click -->
      <p><a href={formatPlace(place)} onmousedown={(event) => event.preventDefault()} onclick={onLink}>Learn more</a>
        {#if hasKey}<span class="muted">(or press ?)</span>{/if}</p>
    {/if}
  {/if}
</div>
