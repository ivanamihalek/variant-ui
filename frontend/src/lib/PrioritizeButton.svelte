<script lang="ts">
  import type { DatasetSummary, Flavor } from './api'
  import { tip } from './guidance/tip.svelte'
  import { prioritizeState } from './prioritize'

  interface Props {
    dataset: DatasetSummary
    shown: Flavor
    onSwitch: (flavor: Flavor) => void
  }
  let { dataset, shown, onSwitch }: Props = $props()
  const button = $derived(prioritizeState(dataset, shown))
</script>

<!-- not `disabled`, which would keep the keyboard from reaching the explanation -->
<button type="button" class={['toggle', { on: button.isOn }]} aria-pressed={button.isOn} data-tour="prioritize"
        aria-disabled={button.target === null} {@attach tip(button.explanation)}
        onclick={() => button.target !== null && onSwitch(button.target)}>
  Prioritize: {button.isOn ? 'on' : 'off'}
</button>
