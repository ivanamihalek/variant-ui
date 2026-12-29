<script lang="ts">
  import type { Snippet } from 'svelte'
  import { ApiClient } from './lib/api'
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
</script>

<header class="app-header">
  <a class="app-name" href="/" onclick={(event) => router.follow(event, { page: 'datasets' })}>Variant UI</a>
  <span class="muted">For teaching, not for clinical use</span>
</header>
<div class="app-body">
  <main>
    {#key visit}
      {#if route.page === 'datasets'}
        <Datasets {api} {router} />
      {:else if route.page === 'variants'}
        <Variants {api} {router} {route} />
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
    <aside class="app-panel">{@render panel()}</aside>
  {/if}
</div>
