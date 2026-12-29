<script lang="ts">
  import { GLOSSARY } from './glossary'
  import { placeBeside } from './placement'
  import { TOOLTIP_ID, tipState } from './tip.svelte'

  let box: HTMLDivElement
  const open = $derived(tipState.open)

  $effect(() => {
    if (!open) {
      if (box.matches(':popover-open')) box.hidePopover()
      return
    }
    // in the top layer, so that no scrolling part of the page can cut it off
    if (!box.matches(':popover-open')) box.showPopover()
    place(open.anchor)
  })

  function place(anchor: Element): void {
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

  function onScroll(event: Event): void {
    if (!open || event.target === box) return
    const { top, bottom } = open.anchor.getBoundingClientRect()
    const isInWindow = bottom > 0 && top < document.documentElement.clientHeight
    if (tipState.isFocused && isInWindow) place(open.anchor)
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
  {/if}
</div>
