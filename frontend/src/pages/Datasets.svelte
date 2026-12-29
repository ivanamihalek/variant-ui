<script lang="ts">
  import { onMount } from 'svelte'
  import { errorText, isAbort, type ApiClient, type BusyNotice, type DatasetSummary } from '../lib/api'
  import { ANALYSIS_LABELS, buildLabel, canOpen, fileToOpen, FLAVOR_LABELS, STATE_NOTES } from '../lib/datasets'
  import { tip } from '../lib/guidance/tip.svelte'
  import { MODES } from '../lib/modes'
  import { formatRoute, variantsRoute, type Router } from '../lib/router'

  let { api, router }: { api: ApiClient; router: Router } = $props()

  let datasets = $state.raw<DatasetSummary[] | null>(null)
  let error = $state<string | null>(null)
  let busy = $state.raw<BusyNotice | null>(null)
  const request = new AbortController()

  async function load(): Promise<void> {
    error = null
    try {
      const options = { signal: request.signal, onBusy: (notice: BusyNotice) => (busy = notice) }
      datasets = (await api.datasets(options)).datasets
    } catch (problem) {
      if (!isAbort(problem)) error = errorText(problem)
    }
    busy = null
  }

  onMount(() => {
    document.title = 'Variant UI'
    void load()
    return () => request.abort()
  })
</script>

{#snippet content(dataset: DatasetSummary)}
  <h2>{dataset.title}</h2>
  {#if dataset.description}<p>{dataset.description}</p>{/if}
  <p class="badges">
    <span class="badge" {@attach tip(dataset.build === 'unknown' ? 'build_unknown' : 'build')}>{buildLabel(dataset.build)}</span>
    <span class="badge" {@attach tip(MODES[dataset.analysis].term)}>{ANALYSIS_LABELS[dataset.analysis]}</span>
  </p>
  <p class="muted">Files:</p>
  <ul class="files">
    {#each dataset.flavors as file (file.flavor)}
      <li>
        {FLAVOR_LABELS[file.flavor]}{#if file === fileToOpen(dataset)}<span class="muted">, opens first</span>{/if}
        {#if file.index !== 'ready'}
          <span class={canOpen(file) ? 'warning' : 'muted'}>({STATE_NOTES[file.index]})</span>
        {/if}
      </li>
    {/each}
  </ul>
{/snippet}

<div class="page">
  <h1>Choose a dataset</h1>
  {#if error}
    <p class="notice error" role="alert">
      {error} <button type="button" onclick={() => void load()}>Try again</button>
    </p>
  {:else if datasets === null}
    <p role="status">{busy ? `${busy.detail} Trying again soon.` : 'Loading the datasets…'}</p>
  {:else if datasets.length === 0}
    <p>There are no datasets on this server yet.</p>
  {:else}
    <p class="muted">Each dataset is a list of genetic variants. Open one to browse it.</p>
    <ul class="cards">
      {#each datasets as dataset (dataset.base)}
        {const file = $derived(fileToOpen(dataset))}
        <li>
          {#if file}
            {const route = $derived(variantsRoute(dataset.base, file.flavor))}
            <a class="card" href={formatRoute(route)} onclick={(event) => router.follow(event, route)}>
              {@render content(dataset)}
            </a>
          {:else}
            <div class="card disabled" role="link" aria-disabled="true" tabindex="0">
              {@render content(dataset)}
              <p><strong>Cannot be opened</strong></p>
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</div>
