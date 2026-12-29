<script lang="ts">
  import { formatPlace, type HelpPlace } from './helpIndex'

  interface Props {
    /** null if the drawer is closed */
    place: HelpPlace | null
    onPlace: (place: HelpPlace) => void
    onClose: () => void
  }
  let { place, onPlace, onClose }: Props = $props()

  let dialog: HTMLDialogElement
  const isOpen = $derived(place !== null)
  /** so that selecting text and letting go outside does not close the drawer */
  let isPressedOutside = false

  $effect(() => {
    // modal: the page behind cannot change, and the browser gives the focus back at the end, without scrolling
    if (isOpen && !dialog.open) dialog.showModal()
    if (!isOpen && dialog.open) dialog.close()
  })

  /** Before anything else on the page, where Escape would close the details as well. */
  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Escape' || !isOpen) return
    event.stopPropagation()
    event.preventDefault()
    dialog.close()
  }
</script>

<svelte:window onkeydowncapture={onKeydown} />

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions (Escape does the same) -->
<dialog class="help-drawer" aria-label="Help" bind:this={dialog} onclose={onClose}
        onpointerdown={(event) => (isPressedOutside = event.target === dialog)}
        onclick={(event) => { if (isPressedOutside && event.target === dialog) dialog.close() }}>
  {#if place}
    <div class="help-top">
      <strong>Help</strong>
      <a href={formatPlace(place)} target="_blank" rel="noopener">Open as full page</a>
      <button type="button" onclick={() => dialog.close()}>Close</button>
    </div>
    {#await import('./HelpContent.svelte')}
      <p class="notice" role="status">Loading…</p>
    {:then { default: HelpContent }}
      <HelpContent {place} {onPlace} />
    {:catch}
      <p class="notice error" role="alert">The help could not be loaded. Reload the page and try again.</p>
    {/await}
  {/if}
</dialog>
