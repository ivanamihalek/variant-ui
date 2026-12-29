import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from 'vitest'
import { GLOSSARY } from './glossary'
import { placeBeside, type Box } from './placement'

const SOURCE = join(import.meta.dirname, '../..')
/** where the code names a term: attachments, the component, tables of columns and modes, and snippets of the panel */
const USES = [/\btip\(([^)]*)\)/g, /<Term id=("[^"]*"|\{[^}]*\})/g, /\bterm: ('[^']*')/g, /explanation: ([^}]*)\}/g,
              /@render (?:item|callRow)\(('[^']*')/g, /@render textField\('[^']*', '[^']*', ('[^']*')/g]

test('every term used in the code is in the glossary', () => {
  const files = readdirSync(SOURCE, { recursive: true, encoding: 'utf-8' })
    .filter((name) => /\.(svelte|ts)$/.test(name) && !name.endsWith('.test.ts'))
  const used = new Set<string>()
  for (const name of files) {
    const text = readFileSync(join(SOURCE, name), 'utf-8')
    for (const use of USES) {
      for (const [, expression] of text.matchAll(use)) {
        for (const [, id] of expression!.matchAll(/['"]([a-z_]+)['"]/g)) used.add(id!)
      }
    }
  }
  used.delete('unknown')
  expect(used.size).toBeGreaterThan(50)
  expect([...used].filter((id) => !(id in GLOSSARY))).toEqual([])
})

test('the entries are complete', () => {
  for (const [id, entry] of Object.entries(GLOSSARY)) {
    expect(entry.id).toBe(id)
    expect([entry.term, entry.short, entry.long].every((text) => text.trim().length > 2)).toBe(true)
  }
})

test('a tooltip stays in the window and off its trigger', () => {
  const view = { width: 1000, height: 600 }
  const size = { width: 300, height: 120 }
  const overlaps = (a: Box, b: Box) => a.left < b.left + b.width && b.left < a.left + a.width &&
    a.top < b.top + b.height && b.top < a.top + a.height
  for (const left of [0, 400, 950]) {
    for (const top of [0, 250, 470, 580]) {
      for (const height of [20, 300]) {
        const anchor = { left, top, width: 50, height }
        const place = placeBeside(anchor, size, view)
        const box = { ...place, width: size.width, height: Math.min(size.height, place.maxHeight) }
        expect(overlaps(anchor, box)).toBe(false)
        expect(box.left).toBeGreaterThanOrEqual(0)
        expect(box.left + box.width).toBeLessThanOrEqual(view.width)
        expect(box.top).toBeGreaterThanOrEqual(0)
        expect(box.top + box.height).toBeLessThanOrEqual(view.height)
      }
    }
  }
})
