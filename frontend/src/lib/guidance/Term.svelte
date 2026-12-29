<script lang="ts">
  import type { Snippet } from 'svelte'
  import { GLOSSARY, type TermId } from './glossary'
  import { tip } from './tip.svelte'

  /** A word with an explanation. Without content, it is the term as written in the glossary. */
  let { id, children }: { id: TermId; children?: Snippet } = $props()
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (the explanation has to be within reach of the keyboard) -->
<span class="term" tabindex="0" {@attach tip(id)}>{#if children}{@render children()}{:else}{GLOSSARY[id].term}{/if}</span>
