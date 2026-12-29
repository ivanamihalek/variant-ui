<script lang="ts">
  import type { Snippet } from 'svelte'
  import { ApiClient, type Analysis } from './lib/api'
  import { tipState } from './lib/guidance/tip.svelte'
  import Tooltip from './lib/guidance/Tooltip.svelte'
  import Tour from './lib/guidance/Tour.svelte'
  import HelpDrawer from './lib/help/HelpDrawer.svelte'
  import { acceptsText, placeFor, placeOfTerm, type HelpPlace } from './lib/help/helpIndex'
  import { Router } from './lib/router'
  import Datasets from './pages/Datasets.svelte'
  import Gene from './pages/Gene.svelte'
  import Variants from './pages/Variants.svelte'

  const api = new ApiClient()
  const router = new Router((next) => {
    route = next
    visit++
    help = null
  })
  let route = $state.raw(router.route)
  /** counts the navigations, so that each of them starts with a fresh page */
  let visit = $state(0)
  /** content of the panel on the right; there is no panel without it */
  let panel = $state.raw<Snippet | null>(null)
  let analysis = $state<Analysis | null>(null)
  /** what the help drawer shows; null if it is closed */
  let help = $state.raw<HelpPlace | null>(null)
  let panelWidth = $state(380)
  let windowWidth = $state(window.innerWidth)
  let tour: Tour | undefined = $state()

  const NARROWEST_PANEL = 280
  const WIDEST_PART = 0.6
  const KEY_STEP = 20
  const widest = $derived(Math.max(NARROWEST_PANEL, Math.round(windowWidth * WIDEST_PART)))
  const shownWidth = $derived(Math.max(NARROWEST_PANEL, Math.min(widest, panelWidth)))

  function openHelp(): void {
    help = placeFor({ page: route.page, analysis, hasDetails: panel !== null })
  }

  /** `?` explains the word that has the focus, else the page. */
  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== '?' || event.ctrlKey || event.metaKey || event.altKey) return
    if (route.page === 'help' || help !== null || acceptsText(event.target as Element)) return
    event.preventDefault()
    const term = tipState.termForKey
    tipState.hide()
    if (term === null) openHelp()
    else help = placeOfTerm(term)
  }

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

<svelte:window bind:innerWidth={windowWidth} onkeydown={onKeydown} />

<header class="app-header">
  <a class="app-name" href="/" onclick={(event) => router.follow(event, { page: 'datasets' })}>Variant UI</a>
  <span class="muted">For teaching, not for clinical use</span>
  <div class="header-end">
    {#if route.page === 'variants'}<button type="button" onclick={() => tour?.start()}>Tour</button>{/if}
    {#if route.page !== 'help'}
      <!-- the mouse leaves the focus where it is, so that the arrow keys go on in the table afterwards -->
      <button type="button" title="Or press ? on the keyboard" onmousedown={(event) => event.preventDefault()}
              onclick={openHelp}>Help</button>
    {/if}
  </div>
</header>
<div class="app-body">
  <main>
    <!-- the help page keeps the search from topic to topic -->
    {#key route.page === 'help' ? 'help' : visit}
      {#if route.page === 'datasets'}
        <Datasets {api} {router} />
      {:else if route.page === 'variants'}
        <Variants {api} {router} {route} onPanel={(content) => (panel = content)}
                  onAnalysis={(found) => (analysis = found)} />
      {:else if route.page === 'gene'}
        <Gene {api} {router} {route} />
      {:else if route.page === 'help'}
        {#await import('./pages/Help.svelte')}
          <p class="notice" role="status">Loading…</p>
        {:then { default: Help }}
          <Help {router} place={route} />
        {:catch}
          <p class="notice error" role="alert">The help could not be loaded. Reload the page to try again.</p>
        {/await}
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
<Tooltip onLearnMore={(place) => (help = place)} />
<HelpDrawer place={help} onPlace={(place) => (help = place)} onClose={() => (help = null)} />
