/** Addresses of pages about a variant or gene. Nothing here contacts these sites. */

import type { Build } from '../api'

export interface LinkSubject {
  build: Build
  contig: string
  pos: number
  ref: string
  alt: string
  gene: string | null
  proteinAccession: string | null
}

export interface ExternalLink {
  site: 'gnomAD' | 'ClinVar' | 'UniProt'
  label: string
  url: string
}

export interface Links {
  links: ExternalLink[]
  /** why some links are missing, in whole sentences */
  notes: string[]
}

const GNOMAD = 'https://gnomad.broadinstitute.org'
const CLINVAR = 'https://www.ncbi.nlm.nih.gov/clinvar/'
const UNIPROT = 'https://www.uniprot.org/uniprotkb'
const GNOMAD_DATASETS = { GRCh37: 'gnomad_r2_1', GRCh38: 'gnomad_r4' }
const GNOMAD_NAMES = { GRCh37: 'v2.1.1', GRCh38: 'v4' }
const CLINVAR_FIELDS = { GRCh37: 'chrpos37', GRCh38: 'chrpos38' }
const CHROMOSOMES = [...Array.from({ length: 22 }, (_, i) => String(i + 1)), 'X', 'Y', 'M']
const ENSEMBL_GENE = /^ENSG\d+(\.\d+)?$/
const BASES = /^[ACGT]+$/

/** `7`, `X` or `M`, without `chr`. null for other contigs, which the sites do not have. */
export function chromosomeOf(contig: string): string | null {
  const plain = contig.replace(/^chr/i, '').toUpperCase()
  const name = plain === 'MT' ? 'M' : plain
  return CHROMOSOMES.includes(name) ? name : null
}

/** The shortest form with at least one base each, as in gnomAD. Rows of sites with several alleles may be longer. */
export function trimAlleles(pos: number, ref: string, alt: string): { pos: number; ref: string; alt: string } {
  let end = 0
  while (Math.min(ref.length, alt.length) - end > 1 && ref.at(-1 - end) === alt.at(-1 - end)) end++
  const [shortRef, shortAlt] = [ref.slice(0, ref.length - end), alt.slice(0, alt.length - end)]
  let start = 0
  while (Math.min(shortRef.length, shortAlt.length) - start > 1 && shortRef[start] === shortAlt[start]) start++
  return { pos: pos + start, ref: shortRef.slice(start), alt: shortAlt.slice(start) }
}

function address(base: string, parameters: Record<string, string>): string {
  return `${base}?${new URLSearchParams(parameters)}`
}

function addPositionLinks(subject: LinkSubject, result: Links): void {
  const { build, contig } = subject
  if (build === 'unknown') {
    result.notes.push('The genome build of this file is unknown, so there are no links that go by position, and none to ' +
      'gnomAD: they could lead to a different variant.')
    return
  }
  const chromosome = chromosomeOf(contig)
  if (chromosome === null) {
    result.notes.push(`gnomAD and ClinVar cannot be searched by position on ${contig}.`)
    return
  }
  if (build === 'GRCh37' && /^chrm$/i.test(contig)) {
    result.notes.push('There are no links by position: in GRCh37 files, chrM is often an older mitochondrial sequence with ' +
      'other positions.')
    return
  }
  const { pos, ref, alt } = trimAlleles(subject.pos, subject.ref.toUpperCase(), subject.alt.toUpperCase())
  const dataset = GNOMAD_DATASETS[build]
  const name = `gnomAD ${GNOMAD_NAMES[build]}`
  if (chromosome === 'M' && build === 'GRCh37') {
    result.notes.push('gnomAD has no mitochondrial variants for GRCh37.')
  } else if (BASES.test(ref + alt) && (ref.length === 1 || alt.length === 1)) {
    const url = address(`${GNOMAD}/variant/${chromosome}-${pos}-${ref}-${alt}`, { dataset })
    result.links.push({ site: 'gnomAD', label: `This variant in ${name}`, url })
  } else if (chromosome !== 'M') {
    const url = address(`${GNOMAD}/region/${chromosome}-${pos}-${pos + ref.length - 1}`, { dataset })
    result.links.push({ site: 'gnomAD', label: `This position in ${name}`, url })
    result.notes.push('gnomAD lists changes of several neighboring bases one by one, so the link leads to the position.')
  }
  const last = pos + ref.length - 1
  const range = last > pos ? `${pos}:${last}` : String(pos)
  const term = `${chromosome === 'M' ? 'MT' : chromosome}[chr] AND ${range}[${CLINVAR_FIELDS[build]}]`
  result.links.push({ site: 'ClinVar', label: `This position in ClinVar (${build})`, url: address(CLINVAR, { term }) })
}

function addGeneLinks({ build, gene, proteinAccession }: LinkSubject, result: Links): void {
  const isId = gene !== null && ENSEMBL_GENE.test(gene)
  if (gene !== null && build !== 'unknown') {
    const id = encodeURIComponent(isId ? gene.split('.')[0]! : gene)
    const url = address(`${GNOMAD}/gene/${id}`, { dataset: GNOMAD_DATASETS[build] })
    result.links.push({ site: 'gnomAD', label: `Gene ${gene} in gnomAD ${GNOMAD_NAMES[build]}`, url })
  }
  // ClinVar knows genes only by their symbols
  if (gene !== null && !isId) {
    result.links.push({ site: 'ClinVar', label: `Gene ${gene} in ClinVar`,
                        url: address(CLINVAR, { term: `${gene}[gene]` }) })
  }
  if (proteinAccession !== null) {
    // without the number of the isoform
    const accession = proteinAccession.split('-')[0]!
    result.links.push({ site: 'UniProt', label: `Protein ${accession} in UniProt`,
                        url: `${UNIPROT}/${encodeURIComponent(accession)}/entry` })
  } else if (gene !== null) {
    const wanted = isId ? gene.split('.')[0]! : `gene_exact:"${gene.replaceAll('"', '')}"`
    const query = `(${wanted}) AND (organism_id:9606)`
    result.links.push({ site: 'UniProt', label: `Human proteins of ${gene} in UniProt`, url: address(UNIPROT, { query }) })
  }
}

export function makeLinks(subject: LinkSubject): Links {
  const result: Links = { links: [], notes: [] }
  addPositionLinks(subject, result)
  addGeneLinks(subject, result)
  if (subject.gene === null) result.notes.push('This file names no gene here, so there are no links to a gene.')
  return result
}
