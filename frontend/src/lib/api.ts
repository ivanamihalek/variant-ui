/** Typed client of the API, see docs/dev/api.md. Waits and retries when the server is busy. */

export type Flavor = 'raw' | 'annotated' | 'prioritized'
export type Build = 'GRCh37' | 'GRCh38' | 'unknown'
export type Analysis = 'germline' | 'somatic_tumor_normal' | 'somatic_tumor_only'
export type IndexState = 'ready' | 'stale' | 'missing' | 'incompatible'

export interface FlavorSummary {
  flavor: Flavor
  build: Build
  index: IndexState
  fingerprint: string | null
}

export interface DatasetSummary {
  base: string
  title: string
  description: string
  build: Build
  analysis: Analysis
  /** the most preferred first */
  flavors: FlavorSummary[]
  preferred: Flavor
  unprioritized: Flavor | null
}

export interface IndexDetails {
  base: string
  flavor: Flavor
  build: Build
  analysis: Analysis
  fingerprint: string
  is_stale: boolean
  row_count: number
  samples: { name: string; role: string | null }[]
  default_sample: string | null
  columns_with_data: string[]
  annotation_source: string | null
  max_variant_length: number
  skipped: Record<string, number>
  created: string
}

export type Value = string | number | null
export type Row = Value[]

export interface RowPage {
  fingerprint: string
  is_stale: boolean
  total: number
  offset: number
  sample: string | null
  columns: string[]
  rows: Row[]
}

export interface VariantDetails {
  fingerprint: string
  is_stale: boolean
  variant: Record<string, Value>
  calls: Record<string, Value>[]
}

export type GeneState = 'ready' | 'no_gene' | 'unknown_build' | 'other_sequence' | 'missing' | 'unusable' | 'not_found'

/** One transcript and its gene. The positions ascend on either strand, with both ends included. */
export interface GeneModel {
  symbol: string | null
  accession: string
  biotype: string | null
  transcript: string
  transcript_version: number | null
  transcript_biotype: string | null
  is_mane_select: boolean
  /** `gene_only`: the transcript that the file names is not among the gene models */
  match: 'same_version' | 'other_version' | 'unknown_version' | 'gene_only'
  strand: '+' | '-'
  start: number
  end: number
  exons: [number, number][]
  coding: [number, number][]
}

export interface VariantGene {
  fingerprint: string
  is_stale: boolean
  build: Build
  state: GeneState
  /** name of the annotation file */
  source: string | null
  /** only if the state is `ready` */
  gene: GeneModel | null
}

/** The server refuses parameters it does not know, so this has exactly those of the API. */
export interface RowsQuery {
  offset?: number
  limit?: number
  sort?: string
  descending?: boolean
  sample?: string
  gene?: string
  region?: string
  impact?: string[]
  type?: string[]
  pass_only?: boolean
  min_depth?: number
  min_quality?: number
  min_vaf?: number
  max_gnomad_af?: number
  include_missing_af?: boolean
  phase_set?: string
}

export interface BusyNotice {
  detail: string
  /** number of the attempt that was refused, from 1 */
  attempt: number
  waitMs: number
}

export interface RequestOptions {
  signal?: AbortSignal
  /** called each time the server is busy and the request is going to be repeated */
  onBusy?: (notice: BusyNotice) => void
}

export const MAX_ATTEMPTS = 5
const DEFAULT_WAIT_MS = 5000
/** the random part of a wait, relative to the rest */
const WAIT_SPREAD = 0.5
const BUSY_STATUS = [429, 503]

/** `message` can be shown to the user. The status is 0 if there was no answer at all. */
export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

export function isAbort(error: unknown): boolean {
  return error instanceof Error && error.name === 'AbortError'
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

/** `Retry-After` is a number of seconds or a date. */
export function retryAfterMs(header: string | null, now: number): number {
  const text = header?.trim()
  if (!text) return DEFAULT_WAIT_MS
  const ms = /^\d+$/.test(text) ? Number(text) * 1000 : Date.parse(text) - now
  return ms > 0 ? ms : DEFAULT_WAIT_MS
}

export function rowsPath(base: string, flavor: string, query: RowsQuery): string {
  const parameters = new URLSearchParams()
  for (const [name, value] of Object.entries(query)) {
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== null) parameters.append(name, String(item))
    }
  }
  const text = parameters.toString()
  return `${indexPath(base, flavor)}/rows${text ? `?${text}` : ''}`
}

function indexPath(base: string, flavor: string): string {
  return `/api/datasets/${encodeURIComponent(base)}/${encodeURIComponent(flavor)}`
}

function pause(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const stop = () => {
      clearTimeout(timer)
      reject(signal!.reason)
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', stop)
      resolve()
    }, ms)
    signal?.addEventListener('abort', stop, { once: true })
  })
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json()
    if (typeof body?.detail === 'string') return body.detail
  } catch (error) {
    // a proxy answers without JSON
    if (isAbort(error)) throw error
  }
  if (BUSY_STATUS.includes(response.status)) return 'The server is busy.'
  return `The server answered with an error (${response.status}).`
}

export class ApiClient {
  /** no request is sent before this time, so that scrolling does not get around a wait */
  private pausedUntil = 0

  constructor(private readonly fetcher: typeof fetch = (...args) => fetch(...args),
              private readonly random: () => number = Math.random) {}

  datasets(options?: RequestOptions): Promise<{ datasets: DatasetSummary[] }> {
    return this.get('/api/datasets', options)
  }

  details(base: string, flavor: string, options?: RequestOptions): Promise<IndexDetails> {
    return this.get(indexPath(base, flavor), options)
  }

  rows(base: string, flavor: string, query: RowsQuery, options?: RequestOptions): Promise<RowPage> {
    return this.get(rowsPath(base, flavor, query), options)
  }

  variant(base: string, flavor: string, id: number, options?: RequestOptions): Promise<VariantDetails> {
    return this.get(`${indexPath(base, flavor)}/variants/${id}`, options)
  }

  gene(base: string, flavor: string, id: number, options?: RequestOptions): Promise<VariantGene> {
    return this.get(`${indexPath(base, flavor)}/variants/${id}/gene`, options)
  }

  private async get<T>(path: string, { signal, onBusy }: RequestOptions = {}): Promise<T> {
    for (let attempt = 1; ; attempt++) {
      while (this.pausedUntil > Date.now()) await pause(this.pausedUntil - Date.now(), signal)
      signal?.throwIfAborted()
      const response = await this.send(path, signal)
      if (response.ok) return (await response.json()) as T
      const detail = await readError(response)
      if (!BUSY_STATUS.includes(response.status) || attempt === MAX_ATTEMPTS) {
        throw new ApiError(response.status, detail)
      }
      const shortest = retryAfterMs(response.headers.get('Retry-After'), Date.now()) * 2 ** (attempt - 1)
      const waitMs = shortest * (1 + WAIT_SPREAD * this.random())
      this.pausedUntil = Math.max(this.pausedUntil, Date.now() + waitMs)
      onBusy?.({ detail, attempt, waitMs })
    }
  }

  private async send(path: string, signal?: AbortSignal): Promise<Response> {
    try {
      return await this.fetcher(path, { signal, headers: { Accept: 'application/json' } })
    } catch (error) {
      if (isAbort(error)) throw error
      throw new ApiError(0, 'The server cannot be reached. Check your connection.')
    }
  }
}
