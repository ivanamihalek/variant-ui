<script lang="ts">
  import type { Snippet } from 'svelte'
  import { ApiClient } from './lib/api'
  import Tooltip from './lib/guidance/Tooltip.svelte'
  import Tour from './lib/guidance/Tour.svelte'
  import { Router } from './lib/router'
  import Datasets from './pages/Datasets.svelte'
  import Variants from './pages/Variants.svelte'

  const api = new ApiClient()
  const router = new Router((next) => {
    route = next
    visit++
  })
  let route = $state.raw(router.route)
  /** counts the navigations, so that each of them starts with a fresh page */
  let visit = $state(0)
  /** content of the panel on the right; there is no panel without it */
  let panel = $state.raw<Snippet | null>(null)
  let panelWidth = $state(380)
  let windowWidth = $state(window.innerWidth)
  let tour: Tour | undefined = $state()

  const NARROWEST_PANEL = 280
  const WIDEST_PART = 0.6
  const KEY_STEP = 20
  const widest = $derived(Math.max(NARROWEST_PANEL, Math.round(windowWidth * WIDEST_PART)))
  const shownWidth = $derived(Math.max(NARROWEST_PANEL, Math.min(widest, panelWidth)))

  function onDrag(event: PointerEvent): void {
    const handle = event.currentTarget as HTMLElement
    if (handle.hasPointerCapture(event.pointerId)) panelWidth = windowWidth - event.clientX
  }

  function onHandleKey(event: KeyboardEvent): void {
    const direction = { ArrowLeft: 1, ArrowRight: -1 }[event.key]
    if (!direction) return
    event.preventDefault()
    panelWidth = shownWidth + direction * KEY_STEP
  }
</script>

<svelte:window bind:innerWidth={windowWidth} />

<header class="app-header">
  <a class="app-name" href="/" onclick={(event) => router.follow(event, { page: 'datasets' })}>Variant UI</a>
  <span class="muted">For teaching, not for clinical use</span>
  {#if route.page === 'variants'}
    <button type="button" class="header-end" onclick={() => tour?.start()}>Tour</button>
  {/if}
</header>
<div class="app-body">
  <main>
    {#key visit}
      {#if route.page === 'datasets'}
        <Datasets {api} {router} />
      {:else if route.page === 'variants'}
        <Variants {api} {router} {route} onPanel={(content) => (panel = content)} />
      {:else}
        <div class="page">
          <h1>Page not found</h1>
          <p>
            There is nothing at this address.
            <a href="/" onclick={(event) => router.follow(event, { page: 'datasets' })}>See all datasets</a>
          </p>
        </div>
      {/if}
    {/key}
  </main>
  {#if panel}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions (a separator that
      can be moved is a control) -->
    <div class="panel-handle" role="separator" aria-orientation="vertical" aria-label="Width of the panel" tabindex="0"
         aria-valuenow={shownWidth} aria-valuemin={NARROWEST_PANEL} aria-valuemax={widest} onkeydown={onHandleKey}
         onpointerdown={(event) => event.currentTarget.setPointerCapture(event.pointerId)} onpointermove={onDrag}></div>
    <aside class="app-panel" style:width="{shownWidth}px">{@render panel()}</aside>
  {/if}
</div>
{#if route.page === 'variants'}<Tour bind:this={tour} />{/if}
<Tooltip />
