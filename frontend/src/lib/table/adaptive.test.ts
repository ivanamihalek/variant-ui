import { expect, test } from 'vitest'
import { FrameMeter, LEVELS, WINDOW } from './adaptive'

/** Scroll for some windows of frames of equal length. */
function run(meter: FrameMeter, windows: number, duration: number): void {
  meter.stop()
  for (let i = 0; i <= windows * WINDOW; i++) meter.frame(i * duration)
}

test('goes up on a fast computer, and down on a slow one', () => {
  const meter = new FrameMeter()
  const start = LEVELS.indexOf(meter.settings)
  run(meter, 1, 16)
  expect(LEVELS.indexOf(meter.settings)).toBe(start + 1)
  run(meter, 10, 16)
  expect(meter.settings).toBe(LEVELS.at(-1))
  run(meter, 10, 60)
  expect(meter.settings).toBe(LEVELS[0])
})

test('becomes slower to rise after each step down', () => {
  const meter = new FrameMeter()
  run(meter, 1, 60)
  const level = LEVELS.indexOf(meter.settings)
  run(meter, 1, 16)
  expect(LEVELS.indexOf(meter.settings)).toBe(level)
  run(meter, 1, 16)
  expect(LEVELS.indexOf(meter.settings)).toBe(level + 1)
})

test('does not take pauses for slow frames', () => {
  const meter = new FrameMeter()
  const before = meter.settings
  for (let i = 0; i < 5 * WINDOW; i++) meter.frame(i * 5000)
  expect(meter.settings).toBe(before)
})

test('does not glide if less motion is preferred', () => {
  const meter = new FrameMeter(() => true)
  run(meter, 20, 16)
  expect(meter.settings).toEqual({ ...LEVELS.at(-1), isSmooth: false })
})
