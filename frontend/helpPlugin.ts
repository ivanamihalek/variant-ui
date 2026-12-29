/** Turns the user guide, docs/user/*.md, into modules with HTML, so that the browser needs no Markdown parser. */

import { readFile } from 'node:fs/promises'
import { marked, Parser, type Token, type Tokens } from 'marked'
import type { Plugin } from 'vite'

export interface HelpSection {
  /** null for the part before the first heading below the title */
  anchor: string | null
  title: string
  /** without any markup, for the search */
  text: string
}

export interface HelpText {
  title: string
  html: string
  sections: HelpSection[]
}

const TOPIC_FILE = /\/docs\/user\/([a-z_]+)\.md$/
/** "variant_table.md#sorting", "glossary.json#vaf" or "#sorting" */
const TOPIC_LINK = /^(?:([a-z_]+)\.(?:md|json))?(#[\w-]+)?$/
const ENTITIES: Record<string, string> = { '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&amp;': '&' }

function plainText(html: string): string {
  return html.replace(/<[^>]*>/g, ' ').replace(/&(?:lt|gt|quot|#39|amp);/g, (entity) => ENTITIES[entity]!)
    .replace(/\s+/g, ' ').replace(/ (?=[.,;:!?)])/g, '').trim()
}

/** The same as on GitHub, so that links to headings work in both places. */
function slug(title: string): string {
  return title.toLowerCase().replace(/[^\w\s-]/g, '').trim().replace(/\s/g, '-')
}

/** Ids get a prefix, as the drawer is on the same page as the table. */
export function renderTopic(topic: string, source: string): HelpText {
  const fail = (problem: string): never => {
    const message = `docs/user/${topic}.md: ${problem}`
    throw new Error(message)
  }
  const tokens = marked.lexer(source)
  marked.walkTokens(tokens, (token: Token) => {
    if (token.type !== 'link') return
    const match = TOPIC_LINK.exec(token.href)
    if (!match) fail(`'${token.href}' is not a link to a topic of the guide`)
    token.href = `/help/${match![1] ?? topic}${match![2] ?? ''}`
  })
  let html = ''
  const sections: HelpSection[] = []
  for (const token of tokens) {
    if (token.type !== 'heading') {
      const block = marked.parser([token])
      html += block
      const section = sections.at(-1) ?? fail('there is text before the title')
      section.text = `${section.text} ${plainText(block)}`.trim()
      continue
    }
    const { depth, tokens: inline } = token as Tokens.Heading
    const content = Parser.parseInline(inline)
    const title = plainText(content)
    if ((depth === 1) !== (sections.length === 0)) fail('it needs one title, at the top')
    const anchor = depth === 1 ? null : slug(title)
    if (sections.some((section) => section.anchor === anchor)) fail(`there are two headings '${title}'`)
    html += `<h${depth}${anchor === null ? '' : ` id="help-${anchor}"`}>${content}</h${depth}>\n`
    sections.push({ anchor, title, text: '' })
  }
  return { title: sections[0]?.title ?? fail('it is empty'), html, sections }
}

export function helpPlugin(): Plugin {
  return {
    name: 'user-guide',
    enforce: 'pre',
    async load(id) {
      const topic = TOPIC_FILE.exec(id)?.[1]
      if (topic === undefined) return null
      const text = renderTopic(topic, await readFile(id, 'utf-8'))
      return { code: `export default ${JSON.stringify(text)}`, moduleType: 'js' }
    },
  }
}
