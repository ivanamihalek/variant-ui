import { expect, type Page } from '@playwright/test'
import { test } from './console'

const grid = (page: Page) => page.getByRole('grid')
const row = (page: Page, number: number) => page.locator(`#row-${number - 1}`)
const header = (page: Page, name: string) => page.getByRole('columnheader', { name, exact: true })
const panel = (page: Page) => page.getByRole('region', { name: 'Details of the selected variant' })
const matching = (page: Page) => page.getByTestId('matching')
const filters = (page: Page) => page.getByRole('group', { name: 'Filters' })
const tooltip = (page: Page) => page.getByRole('tooltip')
const prioritize = (page: Page) => page.getByRole('button', { name: /^Prioritize/ })

async function open(page: Page, query: string): Promise<void> {
  await page.goto(`/variants?dataset=${query}`)
  await expect(row(page, 1)).toBeVisible()
  await expect(row(page, 1)).not.toHaveAttribute('aria-busy', 'true')
}

async function expectPanelShows(page: Page, number: number): Promise<void> {
  await expect(row(page, number)).toHaveAttribute('aria-busy', 'false')
  const location = await row(page, number).getByRole('gridcell').first().textContent()
  await expect(panel(page).getByRole('heading', { level: 2 })).toHaveText(location!)
  await expect(row(page, number)).toHaveAttribute('aria-selected', 'true')
}

test('select variants with the mouse and the keyboard', async ({ page }) => {
  await open(page, 'many')
  await row(page, 3).click()
  await expectPanelShows(page, 3)
  await expect(panel(page).getByTestId('summary')).toContainText(' at chr')
  await page.keyboard.press('ArrowDown')
  await expectPanelShows(page, 4)
  await page.keyboard.press('ArrowUp')
  await page.keyboard.press('ArrowUp')
  await expectPanelShows(page, 2)
  // the rows there are not loaded yet
  await page.keyboard.press('End')
  const count = Number(await grid(page).getAttribute('aria-rowcount')) - 1
  await expectPanelShows(page, count)
  await page.keyboard.press('Escape')
  await expect(panel(page)).toBeHidden()
  await expect(grid(page)).toBeFocused()
  await expect(page).not.toHaveURL(/variant=/)
})

test('a held arrow key asks for few variants, and the table goes on', async ({ page }) => {
  await open(page, 'many')
  await row(page, 1).click()
  await expectPanelShows(page, 1)
  const requests: string[] = []
  page.on('request', (request) => { if (/variants\/\d+$/.test(request.url())) requests.push(request.url()) })
  for (let i = 0; i < 20; i++) await page.keyboard.press('ArrowDown', { delay: 0 })
  await expectPanelShows(page, 21)
  expect(requests.length).toBeLessThan(20)
})

test('resize and close the panel', async ({ page }) => {
  await open(page, 'many&variant=5')
  await expectPanelShows(page, 5)
  const handle = page.getByRole('separator', { name: 'Width of the panel' })
  const aside = page.locator('.app-panel')
  const width = async () => (await aside.boundingBox())!.width
  const before = await width()
  const box = (await handle.boundingBox())!
  await page.mouse.move(box.x + 2, box.y + 200)
  await page.mouse.down()
  await page.mouse.move(box.x - 98, box.y + 200, { steps: 4 })
  await page.mouse.up()
  expect(await width()).toBeGreaterThan(before + 80)
  await handle.focus()
  const dragged = await width()
  await page.keyboard.press('ArrowRight')
  await expect.poll(width).toBe(dragged - 20)
  await panel(page).getByRole('button', { name: 'Close' }).click()
  await expect(aside).toHaveCount(0)
})

test('links open in a new tab, and fit the build', async ({ page }) => {
  await open(page, 'germline_grch37&variant=1')
  const link = panel(page).getByRole('link', { name: /ClinVar \(GRCh37\)/ })
  await expect(link).toHaveAttribute('href', /clinvar\/\?term=.*chrpos37/)
  await expect(link).toHaveAttribute('target', '_blank')
  await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  await expect(panel(page)).toContainText('names no gene')
})

test('switch prioritization, and keep the variant', async ({ page }) => {
  await open(page, 'phased')
  await expect(prioritize(page)).toHaveAttribute('aria-pressed', 'true')
  await row(page, 1).click()
  await expectPanelShows(page, 1)
  await expect(panel(page).getByRole('heading', { level: 2 })).toHaveText('chr2:5,000')
  await prioritize(page).click()
  await expect(prioritize(page)).toHaveAttribute('aria-pressed', 'false')
  await expect(page).toHaveURL(/flavor=raw/)
  await expect(page).toHaveURL(/variant=4/)
  await expectPanelShows(page, 4)
  // this one is only in the raw file
  await row(page, 1).click()
  await expectPanelShows(page, 1)
  await prioritize(page).click()
  await expect(page.getByText('The selected variant was not found in this file.')).toBeVisible()
  await expect(panel(page)).toBeHidden()
})

test('the button explains why it is disabled', async ({ page }) => {
  await open(page, 'tumor_normal')
  await expect(prioritize(page)).toHaveAttribute('aria-disabled', 'true')
  await prioritize(page).hover()
  await expect(tooltip(page)).toContainText('no prioritized file')
})

test('filter to nothing, and clear', async ({ page }) => {
  await open(page, 'many')
  await page.getByRole('button', { name: 'Filters' }).click()
  const requests: string[] = []
  page.on('request', (request) => { if (request.url().includes('/rows?')) requests.push(request.url()) })
  await filters(page).getByLabel('Gene').pressSequentially('FAKE7', { delay: 40 })
  await expect(matching(page)).toHaveText(/^[\d,]+ of [\d,]+ variants match$/)
  await expect(row(page, 1).getByRole('gridcell').nth(2)).toHaveText('FAKE7')
  expect(requests.every((url) => url.includes('gene=FAKE7&') || url.endsWith('gene=FAKE7'))).toBe(true)
  await filters(page).getByLabel('HIGH').check()
  await filters(page).getByLabel('LOW').check()
  await expect(page).toHaveURL(/gene=FAKE7&impact=HIGH&impact=LOW/)
  await filters(page).getByLabel('Region').fill('chr1:1-2')
  const empty = page.getByTestId('empty')
  await expect(empty).toContainText('Gene FAKE7; Region chr1:1-2; Impact HIGH or LOW')
  await expect(page).toHaveURL(/region=/)
  await page.reload()
  await expect(empty).toBeVisible()
  await page.getByRole('button', { name: /^Remove the filter: Region/ }).click()
  await expect(matching(page)).toHaveText(/^\d+ of/)
  await page.getByRole('button', { name: 'Clear all filters' }).click()
  await expect(matching(page)).toBeHidden()
  await expect(page).not.toHaveURL(/gene=/)
  await expect(page.getByTestId('readout')).toContainText(/of 2\d,\d{3}/)
})

test('phasing: show one set, on its own chromosome', async ({ page }) => {
  await open(page, 'phased&flavor=raw&variant=1')
  await expect(page.getByTestId('skipped')).toContainText('1 larger variant (over 10 bases)')
  await expect(panel(page)).toContainText('The same phase set alone does not mean the same copy')
  await panel(page).getByRole('button', { name: 'Show this phase set in CHILD' }).click()
  await expect(matching(page)).toHaveText('3 of 4 variants match')
  await expect(page).toHaveURL(/region=chr1&phase_set=1000/)
  await page.getByRole('button', { name: /^Remove the filter: Phase set/ }).click()
  await expect(page.getByTestId('readout')).toHaveText('rows 1-4 of 4')
})

test('germline: genotype, zygosity, and a choice of samples', async ({ page }) => {
  await open(page, 'phased&flavor=raw')
  await expect(page.locator('.badges')).toContainText('Germline')
  const cell = async (number: number, name: string) => {
    const index = Number(await header(page, name).getAttribute('aria-colindex'))
    return row(page, number).getByRole('gridcell').nth(index - 1)
  }
  await expect(await cell(4, 'Genotype')).toHaveText('0|1')
  await page.getByRole('combobox', { name: 'Sample' }).selectOption('MOTHER')
  await expect(await cell(4, 'Genotype')).toHaveText('1/1')
  await expect(await cell(4, 'Zygosity')).toHaveText('homozygous')
  await expect(page).toHaveURL(/sample=MOTHER/)
})

test('tumor with normal: both side by side', async ({ page }) => {
  await open(page, 'tumor_normal&variant=1')
  await expect(page.locator('.badges')).toContainText('Somatic, tumor with normal')
  for (const name of ['Tumor depth', 'Normal depth', 'Tumor VAF', 'Normal VAF']) await expect(header(page, name)).toBeVisible()
  await expect(page.getByText('PASS only')).toBeVisible()
  const depths = panel(page).getByRole('row', { name: /^Depth/ }).getByRole('cell')
  await expect(depths).toHaveCount(2)
  await expect(row(page, 1).getByRole('gridcell').nth(3)).toHaveText((await depths.nth(0).textContent())!)
  await expect(row(page, 1).getByRole('gridcell').nth(4)).toHaveText((await depths.nth(1).textContent())!)
  // switching off what is on by default has to survive a reload
  await page.getByRole('button', { name: 'Clear all filters' }).click()
  await expect(page).toHaveURL(/filters=none/)
  await page.reload()
  await expect(row(page, 1)).toBeVisible()
  await expect(page.getByText('PASS only')).toBeHidden()
})

test('tumor only: a notice about germline variants', async ({ page }) => {
  await open(page, 'tumor_only')
  await expect(page.getByTestId('tumor-only')).toContainText('cannot be fully excluded')
  await expect(header(page, 'Tumor VAF')).toBeVisible()
  await expect(header(page, 'Normal VAF')).toHaveCount(0)
})

test('tooltips with the keyboard', async ({ page }) => {
  await open(page, 'germline.demo&variant=1')
  const button = header(page, 'Depth').getByRole('button')
  await page.keyboard.press('Tab')
  await button.focus()
  await expect(tooltip(page)).toContainText('number of sequencing reads')
  await expect(tooltip(page)).toContainText('Click to sort')
  await expect(button).toHaveAttribute('aria-describedby', 'tooltip')
  const [tip, trigger] = [(await tooltip(page).boundingBox())!, (await button.boundingBox())!]
  expect(tip.y >= trigger.y + trigger.height || tip.y + tip.height <= trigger.y).toBe(true)
  // the first Escape is for the tooltip, the second one for the panel
  await page.keyboard.press('Escape')
  await expect(tooltip(page)).toBeHidden()
  await expect(panel(page)).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(panel(page)).toBeHidden()
})

test('every column, filter and label of the panel has a tooltip', async ({ page }) => {
  await open(page, 'germline.demo&variant=1')
  await expect(panel(page).getByTestId('summary')).toBeVisible()
  await page.getByRole('button', { name: 'Filters' }).click()
  await page.keyboard.press('Tab')
  const labels = page.locator('.table-header button, .table-header .term, .filter-bar .field input, .filter-bar select, ' +
    '.details dt .term, .details h3 .term, .details th .term')
  const count = await labels.count()
  expect(count).toBeGreaterThan(40)
  expect(await page.locator('.details dt, .details h3, .details tbody th').count()).toBe(
    await page.locator('.details dt .term, .details h3 .term, .details tbody th .term').count())
  for (const label of await labels.all()) {
    if (await label.isDisabled()) continue
    await label.focus()
    await expect(tooltip(page)).toBeVisible()
    await expect(label).toHaveAttribute('aria-describedby', 'tooltip')
  }
})

test('the tour is offered once, and can be repeated', async ({ page }) => {
  await open(page, 'germline.demo')
  await page.getByRole('button', { name: 'Take the tour' }).click()
  const tour = page.getByRole('dialog', { name: 'Tour' })
  for (let i = 0; i < 4; i++) await tour.getByRole('button', { name: 'Next' }).click()
  await tour.getByRole('button', { name: 'Done' }).click()
  await expect(tour).toBeHidden()
  await page.reload()
  await expect(row(page, 1)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Take the tour' })).toBeHidden()
  await page.getByRole('button', { name: 'Tour', exact: true }).click()
  await expect(tour).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(tour).toBeHidden()
})

test.describe('a wrong region', () => {
  test.use({ expectedErrors: [/422/] })

  test('is explained at its filter', async ({ page }) => {
    await open(page, 'many')
    await page.getByRole('button', { name: 'Filters' }).click()
    await filters(page).getByLabel('Region').fill('chr99')
    await expect(filters(page)).toContainText("there is no chromosome 'chr99' in this file")
    await expect(row(page, 1)).toBeVisible()
    await filters(page).getByLabel('Region').fill('chr2')
    await expect(matching(page)).toHaveText(/of [\d,]+ variants match/)
    await expect(row(page, 1).getByRole('gridcell').first()).toHaveText(/^chr2:/)
  })
})
