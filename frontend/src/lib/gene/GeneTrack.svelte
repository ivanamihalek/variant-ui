<script lang="ts">
  import type { GeneModel } from '../api'
  import { formatInteger } from '../format'
  import Term from '../guidance/Term.svelte'
  import { tip } from '../guidance/tip.svelte'
  import { groupMarks, layoutGene, xOfVariant, type GeneVariant, type Mark } from './geneLayout'

  interface Props {
    gene: GeneModel
    chosen: GeneVariant
    /** the other variants of the dataset between the ends of the transcript */
    others: GeneVariant[]
    /** the picture in words */
    description: string
  }
  let { gene, chosen, others, description }: Props = $props()

  const HEIGHT = 190
  const LABEL_Y = 14
  const BASELINE = 116
  const EXON_HEIGHT = 14
  const CODING_HEIGHT = 28
  const MARK_RADIUS = 4
  /** a higher mark for a stronger impact, so that the color is not the only difference */
  const STEMS: Record<string, number> = { HIGH: 62, MODERATE: 48, LOW: 34 }
  const LOWEST_STEM = 22
  const IMPACTS = ['HIGH', 'MODERATE', 'LOW', 'MODIFIER']
  /** narrower exons have no room for their number */
  const NUMBER_WIDTH = 14
  const LABEL_ROOM = 60
  const MAX_NAMES = 8
  const FIRST_WIDTH = 800
  const ARROW_Y = 160

  let width = $state(FIRST_WIDTH)
  let isTrueScale = $state(false)

  const layout = $derived(layoutGene(gene, width, isTrueScale))
  const marks = $derived(groupMarks(gene, layout, others))
  const chosenX = $derived(xOfVariant(gene, layout, chosen.affected))
  const isForward = $derived(gene.strand === '+')
  const direction = $derived(isForward ? 1 : -1)
  const startX = $derived(isForward ? layout.left : layout.right)
  const labelAnchor = $derived(chosenX < LABEL_ROOM ? 'start' : chosenX > width - LABEL_ROOM ? 'end' : 'middle')

  function impactClass(impact: string | null): string {
    return IMPACTS.includes(impact ?? '') ? impact!.toLowerCase() : 'modifier'
  }

  function namesOf({ variants, impact }: Mark): string {
    const names = variants.slice(0, MAX_NAMES).map(({ name }) => name)
    const hidden = variants.length - names.length
    const more = hidden > 0 ? [`and ${formatInteger(hidden)} more`] : []
    return [`Impact: ${impact ?? 'not in this file'}`, ...names, ...more].join('\n')
  }
</script>

<div class="gene-track" bind:clientWidth={width}>
  <p><label {@attach tip('gene_scale')}><input type="checkbox" bind:checked={isTrueScale}>
    <span class="hinted">True scale</span></label></p>
  <svg {width} height={HEIGHT} role="img" aria-label={description} data-testid="gene-track">
    <line class="intron" x1={layout.left} x2={layout.right} y1={BASELINE} y2={BASELINE} />
    {#each layout.arrows as x, i (i)}
      <path class="intron" d="M {x - 3 * direction} {BASELINE - 4} l {5 * direction} 4 l {-5 * direction} 4" />
    {/each}
    {#each layout.exons as exon (exon.number)}
      <rect class="exon" x={exon.x} y={BASELINE - EXON_HEIGHT / 2} width={exon.width} height={EXON_HEIGHT}>
        <title>Exon {exon.number}</title>
      </rect>
      {#if exon.width >= NUMBER_WIDTH}
        <text x={exon.x + exon.width / 2} y={BASELINE + 30} text-anchor="middle">{exon.number}</text>
      {/if}
    {/each}
    {#each layout.coding as part, i (i)}
      <rect class="coding" x={part.x} y={BASELINE - CODING_HEIGHT / 2} width={part.width} height={CODING_HEIGHT}>
        <title>Coding region</title>
      </rect>
    {/each}
    <!-- where the gene starts, and in which direction it is read -->
    <path class="arrow-line" d="M {startX} {ARROW_Y} h {40 * direction} m {-5 * direction} -4 l {5 * direction} 4 l {-5 * direction} 4" />
    <text x={startX + 46 * direction} y={ARROW_Y + 4} text-anchor={isForward ? 'start' : 'end'}>read in this direction</text>
    <text x={layout.left - 24} y={BASELINE + 5} text-anchor="end">{isForward ? '5′' : '3′'}</text>
    <text x={layout.right + 24} y={BASELINE + 5}>{isForward ? '3′' : '5′'}</text>

    {#each marks as mark (`${mark.x} ${mark.impact}`)}
      {const y = $derived(BASELINE - (STEMS[mark.impact ?? ''] ?? LOWEST_STEM))}
      <line class="stem" x1={mark.x} x2={mark.x} y1={y} y2={BASELINE - EXON_HEIGHT / 2} />
      <circle class={['mark', impactClass(mark.impact)]} cx={mark.x} cy={y} r={MARK_RADIUS} data-testid="other-variant">
        <title>{namesOf(mark)}</title>
      </circle>
    {/each}

    <line class="chosen-line" x1={chosenX} x2={chosenX} y1={LABEL_Y + 14} y2={BASELINE + CODING_HEIGHT / 2 + 3} />
    <path class="chosen" d="M {chosenX - 6} {LABEL_Y + 6} h 12 l -6 10 z" data-testid="chosen-variant">
      <title>{chosen.name}</title>
    </path>
    <text class="chosen-label" x={labelAnchor === 'middle' ? chosenX : labelAnchor === 'start' ? 2 : width - 2} y={LABEL_Y}
          text-anchor={labelAnchor}>This variant</text>

    <text x={layout.left} y={HEIGHT - 6}>{formatInteger(gene.start)}</text>
    <text x={layout.right} y={HEIGHT - 6} text-anchor="end">{formatInteger(gene.end)}</text>
  </svg>
  <ul class="gene-legend">
    {#if gene.coding.length > 0}
      <li><svg width="16" height="16" aria-hidden="true"><rect class="coding" y="1" width="16" height="14" /></svg>
        <Term id="coding_region" /></li>
    {/if}
    <li><svg width="16" height="16" aria-hidden="true"><rect class="exon" y="4" width="16" height="8" /></svg>
      <span><Term id="exon" />{gene.coding.length > 0 ? ', not coding' : ''}</span></li>
    {#if gene.exons.length > 1}
      <li><svg width="16" height="16" aria-hidden="true"><line class="intron" x1="0" x2="16" y1="8" y2="8" /></svg>
        <Term id="intron" /></li>
    {/if}
    {#if others.length > 0}
      <li><span>Other variants, by <Term id="impact">impact</Term>:</span></li>
      {#each IMPACTS as impact (impact)}
        <li><svg width="10" height="16" aria-hidden="true"><circle class="mark {impact.toLowerCase()}" cx="5" cy="8" r="4" /></svg>
          {impact === 'MODIFIER' ? 'MODIFIER or not known' : impact}</li>
      {/each}
    {/if}
  </ul>
</div>
