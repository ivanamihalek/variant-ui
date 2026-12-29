/** The definitions shown in tooltips. Their only source is docs/user/glossary.json, where each is stored under its id. */

import glossary from '../../../../docs/user/glossary.json'

/** The compiler thus refuses ids that are not in the glossary. */
export type TermId = keyof typeof glossary

export interface Definition {
  id: string
  term: string
  short: string
  long: string
}

export const GLOSSARY: Readonly<Record<TermId, Definition>> = glossary
