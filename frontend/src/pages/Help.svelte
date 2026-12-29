<script lang="ts">
  import HelpContent from '../lib/help/HelpContent.svelte'
  import type { HelpPlace } from '../lib/help/helpIndex'
  import { HELP_TEXTS } from '../lib/help/helpTexts'
  import type { Router } from '../lib/router'

  let { router, place }: { router: Router; place: HelpPlace } = $props()

  $effect(() => {
    document.title = `${HELP_TEXTS[place.topic].title} - Help - Variant UI`
  })
</script>

<div class="help-page">
  <HelpContent {place} onPlace={(next) => router.go({ page: 'help', ...next })} />
</div>
