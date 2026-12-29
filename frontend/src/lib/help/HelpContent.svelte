<script lang="ts">
  import { formatPlace, parsePlace, TOPICS, type HelpPlace } from './helpIndex'
  import { HELP_TEXTS, searchHelp } from './helpTexts'

  /** The list of topics, the search, and one topic. Used by the drawer and by the full page. */
  let { place, onPlace }: { place: HelpPlace; onPlace: (place: HelpPlace) => void } = $props()

  let query = $state('')
  let article: HTMLElement
  const text = $derived(HELP_TEXTS[place.topic])
  const isSearching = $derived(query.trim() !== '')
  const results = $derived(searchHelp(query))

  $effect(() => {
    const { anchor } = place
    // the link that led here may be gone; from here, the arrow keys scroll the text
    article.focus({ preventScroll: true })
    const target = anchor === null ? null : article.querySelector(`#help-${CSS.escape(anchor)}`)
    if (target) target.scrollIntoView({ block: 'start' })
    else article.scrollTop = 0
  })

  /** Links to topics change the place. Clicks that open a new tab are left to the browser. */
  function onClick(event: MouseEvent): void {
    const link = (event.target as Element).closest('a')
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    const next = parsePlace(new URL(link.href))
    if (!next) return
    event.preventDefault()
    onPlace(next)
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions (only for the links inside, which
  the keyboard clicks too) -->
<div class="help" onclick={onClick}>
  <nav aria-label="Help topics">
    <input type="search" aria-label="Search the help" placeholder="Search the help" autocomplete="off" bind:value={query}>
    {#if isSearching}
      <p class="muted" role="status">{results.length === 0 ? 'Nothing found. Try a single word.' : 'Found in:'}</p>
      <ul class="results">
        {#each results as { place: found, topicTitle, title, snippet } (formatPlace(found))}
          <li>
            <a href={formatPlace(found)}>{title}</a>
            {#if title !== topicTitle}<span class="muted">in {topicTitle}</span>{/if}
            <p class="muted">{snippet}</p>
          </li>
        {/each}
      </ul>
    {:else}
      <ul>
        {#each TOPICS as topic (topic)}
          <li><a href={formatPlace({ topic, anchor: null })} aria-current={topic === place.topic ? 'page' : undefined}
            >{HELP_TEXTS[topic].title}</a></li>
        {/each}
      </ul>
    {/if}
  </nav>
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (so that the keyboard can scroll it) -->
  <article tabindex="0" aria-label={text.title} bind:this={article}>
    <!-- our own texts, turned into HTML by helpPlugin.ts -->
    {@html text.html}
  </article>
</div>
