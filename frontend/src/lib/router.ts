/** The state of the page as a URL, so that it can be shared as a link. */

import type { Flavor } from './api'
import { parseFilters, writeFilters, type Filters } from './filters/filters'
import { formatPlace, parsePlace, type HelpPlace } from './help/helpIndex'
import { parseSort, type Sort } from './table/sorting'

export interface VariantsRoute {
  page: 'variants'
  dataset: string
  /** null for the preferred one */
  flavor: Flavor | null
  sort: Sort | null
  /** null for the filters that the type of analysis has by default */
  filters: Filters | null
  /** null for the default one */
  sample: string | null
  /** the first visible row, from 0; the URL counts from 1 */
  row: number
  /** id of the selected variant */
  variant: number | null
}

export interface GeneRoute {
  page: 'gene'
  dataset: string
  flavor: Flavor
  /** id of the variant */
  variant: number
}

export type Route = { page: 'datasets' } | { page: 'unknown' } | ({ page: 'help' } & HelpPlace) | VariantsRoute | GeneRoute

const FLAVORS: readonly string[] = ['raw', 'annotated', 'prioritized'] satisfies Flavor[]

function positiveInteger(text: string | null): number | null {
  const value = text !== null && /^\d+$/.test(text) ? Number(text) : 0
  return Number.isSafeInteger(value) && value > 0 ? value : null
}

function parseFlavor(text: string | null): Flavor | null {
  return text !== null && FLAVORS.includes(text) ? (text as Flavor) : null
}

/** Values that make no sense are ignored. */
export function parseRoute(url: URL): Route {
  if (url.pathname === '/') return { page: 'datasets' }
  const place = parsePlace(url)
  if (place) return { page: 'help', ...place }
  const query = url.searchParams
  const dataset = query.get('dataset')
  const flavor = parseFlavor(query.get('flavor'))
  const variant = positiveInteger(query.get('variant'))
  if (url.pathname === '/gene' && dataset && flavor && variant) return { page: 'gene', dataset, flavor, variant }
  if (url.pathname !== '/variants' || !dataset) return { page: 'unknown' }
  return {
    page: 'variants',
    dataset,
    flavor,
    sort: parseSort(query.get('sort'), query.get('descending')),
    filters: parseFilters(query),
    sample: query.get('sample') || null,
    row: (positiveInteger(query.get('row')) ?? 1) - 1,
    variant,
  }
}

export function formatRoute(route: Route): string {
  if (route.page === 'help') return formatPlace(route)
  if (route.page === 'gene') {
    return `/gene?${new URLSearchParams({ dataset: route.dataset, flavor: route.flavor, variant: String(route.variant) })}`
  }
  if (route.page !== 'variants') return '/'
  const query = new URLSearchParams({ dataset: route.dataset })
  if (route.flavor) query.set('flavor', route.flavor)
  if (route.sort) {
    query.set('sort', route.sort.column)
    if (route.sort.descending) query.set('descending', 'true')
  }
  if (route.sample !== null) query.set('sample', route.sample)
  if (route.filters !== null) writeFilters(route.filters, query)
  if (route.row > 0) query.set('row', String(route.row + 1))
  if (route.variant !== null) query.set('variant', String(route.variant))
  return `/variants?${query}`
}

export function variantsRoute(dataset: string, flavor: Flavor | null = null): VariantsRoute {
  return { page: 'variants', dataset, flavor, sort: null, filters: null, sample: null, row: 0, variant: null }
}

export class Router {
  /** `onNavigate` is called when another page has to be shown, but not for `update`. */
  constructor(private readonly onNavigate: (route: Route) => void) {
    window.addEventListener('popstate', () => onNavigate(this.route))
  }

  get route(): Route {
    return parseRoute(new URL(window.location.href))
  }

  /** The page of this program from which a link led to the current one, as it was then. */
  get origin(): Route | null {
    const from: unknown = window.history.state?.from
    return typeof from === 'string' ? parseRoute(new URL(from, window.location.href)) : null
  }

  go(route: Route): void {
    const state = { from: `${window.location.pathname}${window.location.search}` }
    window.history.pushState(state, '', formatRoute(route))
    this.onNavigate(route)
  }

  /** Note a change of the current page in the URL, without a new entry in the history. */
  update(route: Route): void {
    window.history.replaceState(window.history.state, '', formatRoute(route))
  }

  /** For `onclick` of a link. Clicks that open a new tab are left to the browser. */
  follow(event: MouseEvent, route: Route): void {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    this.go(route)
  }
}
