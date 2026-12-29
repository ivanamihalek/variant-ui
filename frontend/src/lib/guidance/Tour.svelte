<script lang="ts">
  import { onMount, tick } from 'svelte'
  import { placeBeside } from './placement'

  /** Marks that the tour was taken or declined. */
  const SEEN_KEY = 'variant-ui-tour-seen'
  /** The targets are marked with `data-tour`. Those that are not on the page are left out. */
  const STEPS: { target: string; title: string; text: string }[] = [
    { target: 'header', title: 'The table',
      text: 'Every row is one variant. Click the name of a column to sort by it, and scroll to see more.' },
    { target: 'mode', title: 'Explanations',
      text: 'Point at a column, a filter, or a word with a dotted line to see what it means. With the keyboard, use Tab, ' +
        'and Escape to close the explanation. “Help” at the top, or the ? key, opens the whole guide.' },
    { target: 'filters', title: 'Filters',
      text: 'Show only the variants that interest you, for example those of one gene. The filters in use are always listed, ' +
        'and can be removed one by one.' },
    { target: 'prioritize', title: 'Prioritization',
      text: 'Some datasets have a file in which the variants were prioritized. This button switches between the two.' },
    { target: 'readout', title: 'Details',
      text: 'Click a row to open its details on the right. The arrow keys then lead from one variant to the next.' },
  ]

  let isOffered = $state(false)
  let steps = $state.raw<typeof STEPS>([])
  let current = $state(0)
  let card: HTMLElement | undefined = $state()
  let previousFocus: Element | null = null
  const step = $derived(steps[current])

  function find(name: string): Element | null {
    return document.querySelector(`[data-tour="${name}"]`)
  }

  function remember(): void {
    isOffered = false
    try {
      localStorage.setItem(SEEN_KEY, 'true')
    } catch {
      // storage may be switched off; the tour is then offered again
    }
  }

  export function start(): void {
    remember()
    previousFocus = document.activeElement
    current = 0
    steps = STEPS.filter(({ target }) => find(target) !== null)
  }

  function end(): void {
    steps = []
    if (previousFocus instanceof HTMLElement) previousFocus.focus()
  }

  function place(): void {
    const target = step && find(step.target)
    if (!target || !card) return
    const { width, height } = card.getBoundingClientRect()
    const view = { width: window.innerWidth, height: window.innerHeight }
    const { left, top } = placeBeside(target.getBoundingClientRect(), { width, height }, view)
    card.style.left = `${left}px`
    card.style.top = `${top}px`
  }

  $effect(() => {
    if (!step) return
    const target = find(step.target)
    target?.classList.add('tour-target')
    void tick().then(() => {
      place()
      card?.querySelector<HTMLElement>('.primary')?.focus()
    })
    return () => target?.classList.remove('tour-target')
  })

  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Escape') return
    event.stopPropagation()
    end()
  }

  onMount(() => {
    try {
      isOffered = localStorage.getItem(SEEN_KEY) === null
    } catch {
      isOffered = true
    }
  })
</script>

<svelte:window onresize={place} />

{#if step}
  <div class="tour-card" role="dialog" aria-label="Tour" tabindex="-1" bind:this={card} onkeydown={onKeydown}>
    <p><strong>{step.title}</strong> <span class="muted">({current + 1} of {steps.length})</span></p>
    <p aria-live="polite">{step.text}</p>
    <p class="buttons">
      {#if current < steps.length - 1}
        <button type="button" class="primary" onclick={() => current++}>Next</button>
        <button type="button" onclick={end}>End the tour</button>
      {:else}
        <button type="button" class="primary" onclick={end}>Done</button>
      {/if}
    </p>
  </div>
{:else if isOffered}
  <div class="tour-card offer" role="region" aria-label="Offer of a tour">
    <p><strong>New here?</strong> A short tour shows how this page works. You can also start it later with “Tour” at the
      top.</p>
    <p class="buttons">
      <button type="button" class="primary" onclick={start}>Take the tour</button>
      <button type="button" onclick={remember}>No, thanks</button>
    </p>
  </div>
{/if}
