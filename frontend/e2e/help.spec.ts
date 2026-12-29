import { expect, type Page } from '@playwright/test'
import { test } from './console'

const drawer = (page: Page) => page.getByRole('dialog', { name: 'Help', exact: true })
const helpButton = (page: Page) => page.getByRole('button', { name: 'Help', exact: true })
const title = (page: Page) => page.getByRole('article').getByRole('heading', { level: 1 })
const topics = (page: Page) => page.getByRole('navigation', { name: 'Help topics' })
const grid = (page: Page) => page.getByRole('grid')
const row = (page: Page, number: number) => page.locator(`#row-${number - 1}`)
const details = (page: Page) => page.getByRole('region', { name: 'Details of the selected variant' })
const tooltip = (page: Page) => page.getByRole('tooltip')

async function openTable(page: Page, query: string): Promise<void> {
  await page.goto(`/variants?dataset=${query}`)
  await expect(page.getByTestId('readout')).toHaveText(/^rows /)
  await expect(page.locator('.table-row[aria-busy="false"]').first()).toBeVisible()
}

const PAGES = [
  { path: '/', ready: 'Choose a dataset', topic: 'Choosing a dataset' },
  { path: '/variants?dataset=germline.demo', ready: 'germline.demo', topic: 'Germline variants' },
  { path: '/variants?dataset=tumor_normal', ready: 'Tumor with matched normal', topic: 'Somatic variants' },
  { path: '/elsewhere', ready: 'Page not found', topic: 'About this program' },
]

for (const { path, ready, topic } of PAGES) {
  test(`open help on ${path}`, async ({ page }) => {
    await page.goto(path)
    await expect(page.getByRole('heading', { name: ready, level: 1 })).toBeVisible()
    if (path.startsWith('/variants')) await expect(page.locator('.badges').first()).toBeVisible()
    await helpButton(page).click()
    await expect(title(page)).toHaveText(topic)
    await drawer(page).getByRole('button', { name: 'Close' }).click()
    await expect(drawer(page)).toBeHidden()
    await page.keyboard.press('?')
    await expect(title(page)).toHaveText(topic)
    await page.keyboard.press('Escape')
    await expect(drawer(page)).toBeHidden()
  })
}

test('the texts are loaded only when help is opened', async ({ page }) => {
  const scripts: string[] = []
  page.on('request', (request) => { if (request.resourceType() === 'script') scripts.push(request.url()) })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Choose a dataset' })).toBeVisible()
  expect(scripts.filter((url) => url.includes('Help'))).toEqual([])
  await page.keyboard.press('?')
  await expect(title(page)).toBeVisible()
  expect(scripts.filter((url) => url.includes('Help')).length).toBeGreaterThan(0)
})

for (const way of ['button', 'key']) {
  test(`closing gives back the place in the table, by ${way}`, async ({ page }) => {
    await openTable(page, 'many&row=3000')
    await row(page, 3003).click()
    await expect(details(page).getByTestId('summary')).toBeVisible()
    const state = async () => ({ url: page.url(), rows: await page.getByTestId('readout').textContent(),
                                 scroll: await grid(page).evaluate((element) => element.scrollTop),
                                 details: await details(page).getByTestId('summary').textContent() })
    await expect(page).toHaveURL(/variant=3003/)
    await expect(grid(page)).toBeFocused()
    const before = await state()
    if (way === 'button') await helpButton(page).click()
    else await page.keyboard.press('?')
    await expect(title(page)).toHaveText('Variant details')
    // keys and links in the help do nothing to the table
    await page.keyboard.press('PageDown')
    await topics(page).getByRole('link', { name: 'Phasing' }).click()
    await expect(title(page)).toHaveText('Phasing')
    await page.keyboard.press('ArrowDown')
    await page.keyboard.press('Escape')
    await expect(drawer(page)).toBeHidden()
    await expect(grid(page)).toBeFocused()
    expect(await state()).toEqual(before)
    await page.keyboard.press('ArrowDown')
    await expect(row(page, 3004)).toHaveAttribute('aria-selected', 'true')
  })
}

test('a click beside the drawer closes it, and nothing else', async ({ page }) => {
  await openTable(page, 'many')
  await page.keyboard.press('?')
  await expect(title(page)).toBeVisible()
  await page.mouse.click(100, 400)
  await expect(drawer(page)).toBeHidden()
  await expect(details(page)).toBeHidden()
})

test('typing ? in a field does not open help', async ({ page }) => {
  await openTable(page, 'many')
  const field = page.getByLabel('Go to row')
  await field.focus()
  await page.keyboard.type('1?')
  await expect(field).toHaveValue('1?')
  await page.getByRole('button', { name: 'Filters' }).click()
  const gene = page.getByRole('group', { name: 'Filters' }).getByLabel('Gene')
  await gene.focus()
  await page.keyboard.type('?')
  await expect(gene).toHaveValue('?')
  await expect(drawer(page)).toBeHidden()
})

test('from a tooltip to its topic, with the mouse', async ({ page }) => {
  await openTable(page, 'germline.demo')
  await page.getByRole('columnheader', { name: 'Depth', exact: true }).getByRole('button').hover()
  await tooltip(page).getByRole('link', { name: 'Learn more' }).click()
  await expect(title(page)).toHaveText('Depth, quality and allele fraction')
  await expect(page.getByRole('article').getByRole('heading', { name: 'Depth', exact: true })).toBeInViewport()
  await expect(tooltip(page)).toBeHidden()
})

test('from a tooltip to its topic, with the keyboard', async ({ page }) => {
  await openTable(page, 'phased&flavor=raw&variant=1')
  const term = details(page).getByText('Haplotype', { exact: true })
  await expect(term).toBeVisible()
  await page.keyboard.press('Tab')
  await term.focus()
  await expect(tooltip(page)).toContainText('or press ?')
  // the link is there for the mouse, also while the word has the focus
  await tooltip(page).getByRole('link', { name: 'Learn more' }).click()
  await expect(title(page)).toHaveText('Phasing')
  await page.keyboard.press('Escape')
  await expect(term).toBeFocused()
  await page.keyboard.press('?')
  await expect(title(page)).toHaveText('Phasing')
  await expect(page.getByRole('article').getByRole('heading', { name: 'Phase set and haplotype' })).toBeInViewport()
})

test('search', async ({ page }) => {
  await page.goto('/')
  await page.keyboard.press('?')
  const field = topics(page).getByRole('searchbox')
  await field.fill('compound heterozygous')
  await topics(page).getByRole('link', { name: 'Dominant and recessive diseases' }).click()
  await expect(title(page)).toHaveText('Germline variants')
  await expect(page.getByRole('article').getByRole('heading', { name: 'Dominant and recessive diseases' })).toBeInViewport()
  await field.fill('zzz?')
  await expect(topics(page)).toContainText('Nothing found')
})

test('the full page has an address of its own', async ({ page, context }) => {
  await page.goto('/')
  await page.keyboard.press('?')
  await topics(page).getByRole('link', { name: 'Limitations' }).click()
  await expect(title(page)).toHaveText('Limitations')
  const opened = context.waitForEvent('page')
  await drawer(page).getByRole('link', { name: 'Open as full page' }).click()
  const full = await opened
  await expect(full).toHaveURL(/\/help\/limitations$/)
  await expect(title(full)).toHaveText('Limitations')
})

test('open a help address directly', async ({ page }) => {
  await page.goto('/help/glossary#vaf')
  await expect(title(page)).toHaveText('Glossary')
  await expect(page).toHaveTitle('Glossary - Help - Variant UI')
  await expect(page.locator('#help-vaf')).toBeInViewport()
  await page.locator('#help-vaf + dd').getByRole('link').click()
  await expect(page).toHaveURL(/\/help\/quality_and_depth#vaf$/)
  await expect(title(page)).toHaveText('Depth, quality and allele fraction')
  await page.goBack()
  await expect(title(page)).toHaveText('Glossary')
  await expect(helpButton(page)).toHaveCount(0)
  await page.goto('/help/nothing')
  await expect(page.getByRole('heading', { name: 'Page not found' })).toBeVisible()
})

test('the printed page has the whole topic, and no navigation', async ({ page }) => {
  await page.goto('/help/variant_table')
  await expect(title(page)).toBeVisible()
  await page.emulateMedia({ media: 'print' })
  await expect(topics(page)).toBeHidden()
  await expect(page.locator('.app-header')).toBeHidden()
  const isWhole = await page.getByRole('article').evaluate((article) => article.scrollHeight <= article.clientHeight + 1 &&
    document.documentElement.scrollHeight >= article.getBoundingClientRect().height)
  expect(isWhole).toBe(true)
})
