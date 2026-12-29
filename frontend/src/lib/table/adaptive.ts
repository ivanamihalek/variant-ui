/** Settings for the speed of this computer, found by measuring the time between frames while scrolling. */

export interface TableSettings {
  /** rows kept in the DOM above and below the visible ones */
  margin: number
  /** blocks loaded ahead */
  prefetch: number
  /** glide after a turn of a mouse wheel */
  isSmooth: boolean
}

export const LEVELS: readonly TableSettings[] = [
  { margin: 3, prefetch: 1, isSmooth: false },
  { margin: 8, prefetch: 1, isSmooth: false },
  { margin: 14, prefetch: 2, isSmooth: true },
  { margin: 24, prefetch: 3, isSmooth: true },
]
const START_LEVEL = 1
/** frames measured before the level may change */
export const WINDOW = 30
const SLOW_FRAME_MS = 25
/** longer ones are pauses, not slow frames */
const PAUSE_MS = 500
const MANY_SLOW = 0.2
const FEW_SLOW = 0.05

export class FrameMeter {
  private level = START_LEVEL
  private lastTime: number | null = null
  private frames = 0
  private slowFrames = 0
  private goodWindows = 0
  /** Doubles after each step down, so that the level does not swing back and forth. */
  private windowsToRise = 1

  constructor(private readonly prefersReducedMotion: () => boolean = () => false) {}

  get settings(): TableSettings {
    const settings = LEVELS[this.level]!
    return settings.isSmooth && this.prefersReducedMotion() ? { ...settings, isSmooth: false } : settings
  }

  /** Call for each frame while scrolling. Returns whether the settings have changed. */
  frame(time: number): boolean {
    const duration = this.lastTime === null ? null : time - this.lastTime
    this.lastTime = time
    if (duration === null || duration > PAUSE_MS) return false
    this.frames++
    if (duration > SLOW_FRAME_MS) this.slowFrames++
    return this.frames >= WINDOW && this.judge()
  }

  /** Scrolling has stopped, so the time until the next frame says nothing. */
  stop(): void {
    this.lastTime = null
  }

  private judge(): boolean {
    const share = this.slowFrames / this.frames
    this.frames = 0
    this.slowFrames = 0
    if (share > MANY_SLOW) {
      this.goodWindows = 0
      if (this.level === 0) return false
      this.level--
      this.windowsToRise *= 2
      return true
    }
    this.goodWindows = share < FEW_SLOW ? this.goodWindows + 1 : 0
    if (this.goodWindows < this.windowsToRise || this.level === LEVELS.length - 1) return false
    this.goodWindows = 0
    this.level++
    return true
  }
}
