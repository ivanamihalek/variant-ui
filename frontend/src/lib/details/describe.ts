/** Plain words for the values of a variant. */

import type { Value } from '../api'
import { formatInteger } from '../format'
import { trimAlleles } from './links'

const CONSEQUENCES: Record<string, string> = {
  missense_variant: 'changes one amino acid of the protein',
  synonymous_variant: 'changes the DNA but not the protein',
  stop_gained: 'puts a stop signal into the protein, which cuts it short',
  stop_lost: 'removes the stop signal, which makes the protein longer',
  start_lost: 'removes the start signal of the protein',
  frameshift_variant: 'shifts the reading frame, which garbles the rest of the protein',
  inframe_insertion: 'adds amino acids to the protein',
  inframe_deletion: 'removes amino acids from the protein',
  splice_donor_variant: 'hits a splice site, so the RNA may be put together wrongly',
  splice_acceptor_variant: 'hits a splice site, so the RNA may be put together wrongly',
  splice_region_variant: 'lies near a splice site',
  intron_variant: 'lies in an intron, which is removed from the RNA',
  '5_prime_UTR_variant': 'lies in the RNA before the part that codes for the protein',
  '3_prime_UTR_variant': 'lies in the RNA after the part that codes for the protein',
  upstream_gene_variant: 'lies before the start of the gene',
  downstream_gene_variant: 'lies after the end of the gene',
  intergenic_variant: 'lies between genes',
}

/** "missense variant, splice region variant" */
export function consequenceText(consequence: string): string {
  return consequence.split('&').map((term) => term.replaceAll('_', ' ')).join(', ')
}

function bases(count: number): string {
  return `${count} base${count === 1 ? '' : 's'}`
}

function changeText(variant: Record<string, Value>): string {
  const { ref, alt } = trimAlleles(Number(variant.pos), String(variant.ref), String(variant.alt))
  switch (variant.type) {
    case 'snv': return `The base ${ref} is replaced by ${alt}`
    case 'insertion': return `An insertion of ${bases(alt.length - ref.length)}`
    case 'deletion': return `A deletion of ${bases(ref.length - alt.length)}`
    default: return `A replacement of ${ref} by ${alt}`
  }
}

/** One sentence about what the variant is, where it is, and what it is predicted to do. */
export function summarize(variant: Record<string, Value>): string {
  const place = `at ${variant.contig}:${formatInteger(Number(variant.pos))}`
  const gene = variant.gene === null ? '' : `, in or near the gene ${variant.gene}`
  // the first term is the most severe one
  const known = CONSEQUENCES[String(variant.consequence).split('&')[0]!]
  const effect = known ? `. It is predicted that it ${known}` : ''
  return `${changeText(variant)} ${place}${gene}${effect}.`
}

const PROTEIN_CONSEQUENCES = ['missense_variant', 'stop_gained', 'stop_lost', 'start_lost', 'frameshift_variant',
                              'protein_altering_variant', 'transcript_ablation']

/** Whether the protein is predicted to differ, by the consequence, or by the change in the protein if there is none. */
export function changesProtein({ consequence, protein_change: change }: Record<string, Value>): boolean {
  if (typeof consequence === 'string') {
    // conservative_inframe_deletion and others like it
    return consequence.split('&').some((term) => PROTEIN_CONSEQUENCES.includes(term) || /inframe_(insertion|deletion)$/.test(term))
  }
  return typeof change === 'string' && !/=\)?$/.test(change)
}

/** From the genotype alone. The numbers refer to all alleles of the site. */
export function zygosity(genotype: Value): string {
  if (typeof genotype !== 'string') return ''
  const alleles = genotype.split(/[/|]/)
  if (alleles.every((allele) => allele === '.')) return 'not called'
  if (alleles.includes('.')) return 'partly called'
  if (alleles.length === 1) return alleles[0] === '0' ? 'reference, one copy' : 'one copy'
  if (new Set(alleles).size > 1) return 'heterozygous'
  return alleles[0] === '0' ? 'reference' : 'homozygous'
}

const SKIPPED: Record<string, [string, string]> = {
  long_indel: ['larger variant', 'larger variants'],
  symbolic: ['structural variant', 'structural variants'],
  breakend: ['breakend', 'breakends'],
  spanning_deletion: ['allele removed by another deletion', 'alleles removed by another deletion'],
  reference: ['record without a variant', 'records without a variant'],
  malformed: ['record that could not be read', 'records that could not be read'],
}

/** "3 larger variants (over 10 bases), 1 breakend". Empty if nothing was skipped. */
export function skippedText(skipped: Record<string, number>, maxLength: number): string {
  const names = [...new Set([...Object.keys(SKIPPED), ...Object.keys(skipped)])].filter((name) => skipped[name])
  return names.map((name) => {
    const count = skipped[name]!
    const plain = name.replaceAll('_', ' ')
    const [one, many] = SKIPPED[name] ?? [plain, plain]
    const limit = name === 'long_indel' ? ` (over ${bases(maxLength)})` : ''
    return `${formatInteger(count)} ${count === 1 ? one : many}${limit}`
  }).join(', ')
}
