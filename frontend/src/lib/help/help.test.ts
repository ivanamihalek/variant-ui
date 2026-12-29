import { readdirSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from 'vitest'
import { renderTopic } from '../../../helpPlugin'
import type { Analysis } from '../api'
import { GLOSSARY, type TermId } from '../guidance/glossary'
import { MODES } from '../modes'
import { formatPlace, parsePlace, placeFor, placeOfTerm, TOPICS, type HelpPlace } from './helpIndex'
import { HELP_TEXTS, searchHelp } from './helpTexts'

const GUIDE = join(import.meta.dirname, '../../../../docs/user')
const parse = (path: string) => parsePlace(new URL(path, 'http://localhost'))

function exists({ topic, anchor }: HelpPlace): boolean {
  const { html, sections } = HELP_TEXTS[topic]
  if (anchor === null) return true
  return html.includes(` id="help-${anchor}"`) && sections.some((section) => section.anchor === anchor)
}

test('the topics are the files of the guide', () => {
  const files = readdirSync(GUIDE).filter((name) => name.endsWith('.md')).map((name) => name.replace('.md', ''))
  expect([...TOPICS].sort()).toEqual([...files, 'glossary'].sort())
  for (const topic of TOPICS) expect(HELP_TEXTS[topic].title.length).toBeGreaterThan(3)
})

test('every page and mode has a topic', () => {
  const analyses = [null, ...Object.keys(MODES)] as (Analysis | null)[]
  for (const page of ['datasets', 'variants', 'gene', 'help', 'unknown'] as const) {
    for (const analysis of analyses) {
      for (const hasDetails of [false, true]) expect(exists(placeFor({ page, analysis, hasDetails }))).toBe(true)
    }
  }
  const topicOf = (analysis: Analysis) => formatPlace(placeFor({ page: 'variants', analysis, hasDetails: false }))
  expect(topicOf('germline')).toBe('/help/germline')
  expect(topicOf('somatic_tumor_normal')).toBe('/help/somatic')
  expect(topicOf('somatic_tumor_only')).toBe('/help/somatic#tumor-only')
})

test('every link leads somewhere', () => {
  let count = 0
  for (const topic of TOPICS) {
    for (const [, href] of HELP_TEXTS[topic].html.matchAll(/<a href="([^"]*)"/g)) {
      const place = parse(href!)
      expect(place && exists(place), `${href} in ${topic}`).toBe(true)
      count++
    }
  }
  expect(count).toBeGreaterThan(80)
})

test('"Learn more" leads somewhere for every term', () => {
  for (const id of Object.keys(GLOSSARY) as TermId[]) expect(exists(placeOfTerm(id)), id).toBe(true)
})

test('the glossary has every entry', () => {
  const { html } = HELP_TEXTS.glossary
  const escape = (text: string) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
  for (const { id, term, short, long } of Object.values(GLOSSARY)) {
    expect(html).toContain(`<dt id="help-${id}">${escape(term)}</dt>`)
    expect(html).toContain(escape(short))
    expect(html).toContain(escape(long))
  }
})

test('every topic written by hand ends with common misreadings, except for the introduction', () => {
  for (const topic of TOPICS) {
    if (topic === 'index' || topic === 'glossary') continue
    expect(HELP_TEXTS[topic].sections.at(-1)!.title, topic).toBe('Common misreadings')
  }
})

test('the search finds terms', () => {
  const found = (query: string) => searchHelp(query).map(({ place }) => formatPlace(place))
  expect(found('vaf')).toContain('/help/quality_and_depth#vaf')
  expect(found('GNOMAD frequency')).toContain('/help/glossary#gnomad_af')
  expect(found('compound heterozygous')).toEqual(['/help/germline#dominant-and-recessive-diseases'])
  // markup is not part of the text, and special characters are
  expect(found('ref>alt')).toContain('/help/glossary#change')
  expect(found('href')).toEqual([])
  expect(found('  ')).toEqual([])
  expect(searchHelp('hereditary-nonsense')).toEqual([])
  expect(searchHelp('compound')[0]!.snippet).toContain('compound')
})

test('addresses of topics', () => {
  expect(parse('/help')).toEqual({ topic: 'index', anchor: null })
  expect(parse('/help/glossary#vaf')).toEqual({ topic: 'glossary', anchor: 'vaf' })
  expect(parse('/help/toString')).toBeNull()
  expect(parse('/help/index/more')).toBeNull()
  expect(parse('/help/phasing#"<')).toEqual({ topic: 'phasing', anchor: null })
})

test('mistakes in the guide stop the build', () => {
  expect(renderTopic('x', '# A\n\n## B & c\n\n[d](y_z.md#e-f)').html).toContain('id="help-b--c"')
  expect(renderTopic('x', '# A\n\n[d](#e)').html).toContain('href="/help/x#e"')
  expect(() => renderTopic('x', '# A\n\n[d](../dev/api.md)')).toThrow("'../dev/api.md' is not a link to a topic")
  expect(() => renderTopic('x', '# A\n\n## B\n\n## B')).toThrow('two headings')
  expect(() => renderTopic('x', 'text\n\n# A')).toThrow('before the title')
  expect(() => renderTopic('x', '')).toThrow('empty')
})
