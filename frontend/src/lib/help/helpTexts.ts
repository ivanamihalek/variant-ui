/** The texts of the user guide, and the search in them. Import this only from what is loaded when help is opened. */

import type { HelpSection, HelpText } from '../../../helpPlugin'
import { GLOSSARY, type TermId } from '../guidance/glossary'
import { formatPlace, placeOfTerm, TOPICS, type HelpPlace, type TopicId } from './helpIndex'

const FILES = import.meta.glob<HelpText>('../../../../docs/user/*.md', { eager: true, import: 'default' })
const GLOSSARY_INTRO = 'The words used in this program. The same definitions appear when you point at a word with a dotted ' +
  'line, a column or a filter.'
const MAX_RESULTS = 30
const SNIPPET_BEFORE = 40
const SNIPPET_LENGTH = 140

function escapeHtml(text: string): string {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}

function makeGlossary(topics: Record<string, HelpText>): HelpText {
  const title = 'Glossary'
  const entries = Object.values(GLOSSARY).sort((a, b) => a.term.localeCompare(b.term, 'en'))
  const items = entries.map(({ id, term, short, long }) => {
    const place = placeOfTerm(id as TermId)
    const link = `<a href="${formatPlace(place)}">${escapeHtml(topics[place.topic]!.title)}</a>`
    return `<dt id="help-${id}">${escapeHtml(term)}</dt>\n<dd><p>${escapeHtml(short)}</p>` +
      `<p>${escapeHtml(long)}</p><p class="muted">More: ${link}</p></dd>`
  })
  const sections: HelpSection[] = entries.map(({ id, term, short, long }) => ({ anchor: id, title: term, text: `${short} ${long}` }))
  return { title, html: `<h1>${title}</h1>\n<p>${GLOSSARY_INTRO}</p>\n<dl>\n${items.join('\n')}\n</dl>`,
           sections: [{ anchor: null, title, text: GLOSSARY_INTRO }, ...sections] }
}

function collect(): Record<TopicId, HelpText> {
  const files = Object.entries(FILES).map(([path, text]) => [/(\w+)\.md$/.exec(path)![1]!, text] as const)
  const texts: Record<string, HelpText> = Object.fromEntries(files)
  texts.glossary = makeGlossary(texts)
  return texts as Record<TopicId, HelpText>
}

/** By the name of the topic. */
export const HELP_TEXTS: Readonly<Record<TopicId, HelpText>> = collect()

export interface SearchResult {
  place: HelpPlace
  topicTitle: string
  title: string
  snippet: string
}

/** The part of the text around the first of the words. */
function makeSnippet(text: string, words: string[]): string {
  const found = words.map((word) => text.toLowerCase().indexOf(word)).filter((at) => at >= 0)
  const near = found.length > 0 ? Math.min(...found) - SNIPPET_BEFORE : 0
  const start = near > 0 ? text.indexOf(' ', near) + 1 : 0
  const cut = text.slice(start, start + SNIPPET_LENGTH)
  return `${start > 0 ? '…' : ''}${cut}${start + SNIPPET_LENGTH < text.length ? '…' : ''}`
}

/** Sections that contain all of the words, also inside longer ones. Those with a word in their title come first. */
export function searchHelp(query: string): SearchResult[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (words.length === 0) return []
  const inTitle: SearchResult[] = []
  const inText: SearchResult[] = []
  for (const topic of TOPICS) {
    const { title: topicTitle, sections } = HELP_TEXTS[topic]
    for (const { anchor, title, text } of sections) {
      const heading = title.toLowerCase()
      const all = `${heading} ${text.toLowerCase()}`
      if (!words.every((word) => all.includes(word))) continue
      const results = words.some((word) => heading.includes(word)) ? inTitle : inText
      results.push({ place: { topic, anchor }, topicTitle, title, snippet: makeSnippet(text, words) })
    }
  }
  return [...inTitle, ...inText].slice(0, MAX_RESULTS)
}
