/** Rows of a table too large to load at once, in blocks fetched as they come into view. */

import type { Row } from '../api'

export const BLOCK_SIZE = 200

export interface BlockCacheOptions {
  total: number
  fetchBlock: (offset: number, limit: number, signal: AbortSignal) => Promise<Row[]>
  /** Never called from within `show`. */
  onChange: () => void
  maxBlocks?: number
  maxRequests?: number
  /** pause in a fast drag, in ms, before anything is fetched */
  settleMs?: number
}

export class BlockCache {
  readonly total: number
  /** Nothing more is fetched after an error, until `retry`. */
  error: unknown = null
  /** the least recently used first */
  private readonly blocks = new Map<number, Row[]>()
  private readonly requests = new Map<number, AbortController>()
  /** blocks to have, the most urgent first */
  private wanted: number[] = []
  private first = 0
  private direction = 1
  private timer: ReturnType<typeof setTimeout> | undefined
  private isPaused = false
  private isDisposed = false
  private readonly options: Required<BlockCacheOptions>

  constructor(options: BlockCacheOptions) {
    this.options = { maxBlocks: 40, maxRequests: 3, settleMs: 120, ...options }
    this.total = options.total
  }

  get size(): number {
    return this.blocks.size
  }

  row(index: number): Row | undefined {
    return this.blocks.get(Math.floor(index / BLOCK_SIZE))?.[index % BLOCK_SIZE]
  }

  /** Store a block that was fetched elsewhere. */
  put(offset: number, rows: Row[]): void {
    this.blocks.set(Math.floor(offset / BLOCK_SIZE), rows)
  }

  /** Tell which rows are visible. `prefetch` is the number of blocks to load ahead in the direction of travel. */
  show(first: number, last: number, prefetch: number): void {
    if (this.isDisposed || last < first) return
    const isJump = Math.abs(first - this.first) > BLOCK_SIZE
    if (first !== this.first) this.direction = first > this.first ? 1 : -1
    this.first = first
    this.wanted = this.choose(first, last, prefetch)
    for (const block of this.wanted) this.touch(block)
    for (const [block, request] of this.requests) {
      if (this.wanted.includes(block)) continue
      this.requests.delete(block)
      request.abort()
    }
    clearTimeout(this.timer)
    this.timer = undefined
    if (isJump && !this.isPaused) {
      this.timer = setTimeout(() => {
        this.timer = undefined
        this.fetchMissing()
      }, this.options.settleMs)
    } else {
      this.fetchMissing()
    }
  }

  retry(): void {
    this.error = null
    this.fetchMissing()
  }

  /** Fetch nothing, while the rows are about to be replaced. */
  pause(): void {
    this.isPaused = true
    clearTimeout(this.timer)
    this.timer = undefined
    for (const request of this.requests.values()) request.abort()
    this.requests.clear()
  }

  resume(): void {
    this.isPaused = false
    this.fetchMissing()
  }

  /** Stop all requests. The rows that are loaded can still be read. */
  dispose(): void {
    this.pause()
    this.isDisposed = true
  }

  private choose(first: number, last: number, prefetch: number): number[] {
    const lastBlock = Math.floor((this.total - 1) / BLOCK_SIZE)
    const start = Math.floor(first / BLOCK_SIZE)
    const end = Math.min(lastBlock, Math.floor(last / BLOCK_SIZE))
    const blocks: number[] = []
    for (let block = start; block <= end; block++) blocks.push(block)
    for (let i = 1; i <= prefetch; i++) {
      const block = this.direction > 0 ? end + i : start - i
      if (block >= 0 && block <= lastBlock) blocks.push(block)
    }
    return blocks
  }

  private touch(block: number): void {
    const rows = this.blocks.get(block)
    if (rows === undefined) return
    this.blocks.delete(block)
    this.blocks.set(block, rows)
  }

  private fetchMissing(): void {
    if (this.isDisposed || this.isPaused || this.error !== null || this.timer !== undefined) return
    for (const block of this.wanted) {
      if (this.requests.size >= this.options.maxRequests) return
      if (!this.blocks.has(block) && !this.requests.has(block)) void this.fetch(block)
    }
  }

  private async fetch(block: number): Promise<void> {
    const request = new AbortController()
    this.requests.set(block, request)
    const offset = block * BLOCK_SIZE
    try {
      const rows = await this.options.fetchBlock(offset, Math.min(BLOCK_SIZE, this.total - offset), request.signal)
      // a cancelled request may still be answered
      if (this.requests.get(block) !== request) return
      this.blocks.set(block, rows)
      this.evict()
    } catch (error) {
      if (this.requests.get(block) !== request) return
      this.error = error
    }
    this.requests.delete(block)
    this.fetchMissing()
    this.options.onChange()
  }

  private evict(): void {
    for (const block of this.blocks.keys()) {
      if (this.blocks.size <= this.options.maxBlocks) return
      if (!this.wanted.includes(block)) this.blocks.delete(block)
    }
  }
}
