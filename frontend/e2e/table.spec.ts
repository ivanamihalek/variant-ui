import { expect, test as base, type Page } from '@playwright/test'

const MILLIONS = 5_000_000
const MAX_DOM_ROWS = 150

/** Every test fails on errors in the console, such as those of the Content-Security-Policy. */
const test = base.extend<{ expectedErrors: RegExp[] }>({
  expectedErrors: [[], { option: true }],
  page: async ({ page, expectedErrors }, use) => {
    const errors: string[] = []
    page.on('console', (message) => {
      if (message.type() === 'error' || message.type() === 'warning') errors.push(message.text())
    })
    page.on('pageerror', (error) => errors.push(String(error)))
    await use(page)
    expect(errors.filter((text) => !expectedErrors.some((expected) => expected.test(text)))).toEqual([])
  },
})

const grid = (page: Page) => page.getByRole('grid')
const readout = (page: Page) => page.getByTestId('readout')
const row = (page: Page, number: number) => page.locator(`#row-${number - 1}`)
const header = (page: Page, name: string) => page.getByRole('columnheader', { name })

async function firstVisible(page: Page): Promise<number> {
  const text = await readout(page).textContent()
  return Number(/rows ([\d,]+)-/.exec(text ?? '')?.[1]?.replaceAll(',', ''))
}

async function goToRow(page: Page, number: number): Promise<void> {
  await page.getByLabel('Go to row').fill(String(number))
  await page.getByRole('button', { name: 'Go', exact: true }).click()
}

async function expectInView(page: Page, number: number): Promise<void> {
  await expect(row(page, number)).toBeInViewport({ ratio: 0.99 })
  await expect(row(page, number)).not.toHaveAttribute('aria-busy', 'true')
}

/** Rows whose position is ten times their number, so that each of them can be recognized. */
async function simulateMillions(page: Page): Promise<void> {
  const details = await (await page.request.get('/api/datasets/many/annotated')).json()
  await page.route('**/api/datasets/many/annotated', async (route) => {
    await route.fulfill({ json: { ...details, row_count: MILLIONS } })
  })
  await page.route('**/api/datasets/many/annotated/rows?*', async (route) => {
    const query = new URL(route.request().url()).searchParams
    const offset = Number(query.get('offset'))
    const count = Math.max(0, Math.min(Number(query.get('limit')), MILLIONS - offset))
    const rows = Array.from({ length: count }, (_, i) => [offset + i + 1, 'chr1', (offset + i + 1) * 10, 'A', 'C'])
    await route.fulfill({ json: { fingerprint: details.fingerprint, is_stale: false, total: MILLIONS, offset,
                                  sample: null, columns: ['id', 'contig', 'pos', 'ref', 'alt'], rows } })
  })
}

test('choose a dataset', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Choose a dataset' })).toBeVisible()
  await expect(page.getByText('Synthetic Mutect2-style calls')).toBeVisible()
  const disabled = page.getByRole('link', { name: 'not_indexed' })
  await expect(disabled).toHaveAttribute('aria-disabled', 'true')
  await expect(disabled).toContainText('Ask your instructor to index it')
  await page.getByRole('link', { name: 'germline.demo' }).click()
  await expect(page).toHaveURL(/dataset=germline\.demo&flavor=prioritized/)
  await expect(readout(page)).toHaveText(/^rows 1-\d+ of \d+$/)
  await expectInView(page, 1)
  await expect(page.getByText('Not shown, as this file has no data for them')).toContainText('Homozygotes')
  await page.goBack()
  await expect(page.getByRole('heading', { name: 'Choose a dataset' })).toBeVisible()
})

test('sort on the server', async ({ page }) => {
  await page.goto('/variants?dataset=many')
  await expectInView(page, 1)
  const unsorted = await row(page, 1).textContent()
  await goToRow(page, 3000)
  await expectInView(page, 3000)
  const depth = header(page, 'Depth')
  await expect(depth).toHaveAttribute('aria-sort', 'none')
  await depth.getByRole('button').click()
  await expect(depth).toHaveAttribute('aria-sort', 'ascending')
  await expect(row(page, 1).getByRole('gridcell').nth(3)).toHaveText('5')
  expect(await firstVisible(page)).toBe(1)
  await depth.getByRole('button').click()
  await expect(depth).toHaveAttribute('aria-sort', 'descending')
  await expect(row(page, 1).getByRole('gridcell').nth(3)).not.toHaveText('5')
  await expect(page).toHaveURL(/sort=depth&descending=true/)
  await depth.getByRole('button').click()
  await expect(depth).toHaveAttribute('aria-sort', 'none')
  await expect(row(page, 1)).toHaveText(unsorted!)
})

test('sort a small table without requests', async ({ page }) => {
  await page.goto('/variants?dataset=tumor_normal')
  await expectInView(page, 1)
  const requests: string[] = []
  page.on('request', (request) => requests.push(request.url()))
  await header(page, 'Gene').getByRole('button').click()
  await expect(header(page, 'Gene')).toHaveAttribute('aria-sort', 'ascending')
  const genes = await page.locator('.table-row').evaluateAll((rows) => rows
    .sort((a, b) => Number((a as HTMLElement).dataset.index) - Number((b as HTMLElement).dataset.index))
    .map((element) => element.children[2]!.textContent!))
  expect(genes.length).toBeGreaterThan(20)
  expect(genes).toEqual([...genes].sort())
  await page.waitForTimeout(500)
  expect(requests).toEqual([])
})

test('scroll with the wheel, and keep the DOM small', async ({ page }) => {
  await page.goto('/variants?dataset=many')
  await expectInView(page, 1)
  await grid(page).hover()
  let previous = 1
  for (let i = 0; i < 10; i++) {
    await page.mouse.wheel(0, 700)
    await expect.poll(() => firstVisible(page)).toBeGreaterThan(previous)
    previous = await firstVisible(page)
    expect(await page.locator('.table-row').count()).toBeLessThan(MAX_DOM_ROWS)
  }
  await expectInView(page, previous + 5)
})

test('rows stay in line when the browser brings one into view', async ({ page }) => {
  await page.goto('/variants?dataset=many&row=500')
  await expectInView(page, 500)
  // a row of the margin, below the visible ones
  await page.locator('.table-row').evaluateAll((rows) => rows
    .sort((a, b) => Number((a as HTMLElement).dataset.index) - Number((b as HTMLElement).dataset.index))
    .at(-1)!.scrollIntoView())
  expect(await page.locator('.table-rows').evaluate((element) => element.scrollTop)).toBe(0)
  expect(await page.locator('.stage').evaluate((element) => element.scrollTop)).toBe(0)
})

test('use the keyboard', async ({ page }) => {
  await page.goto('/variants?dataset=many')
  await expectInView(page, 1)
  await grid(page).focus()
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('ArrowDown')
  await expect(grid(page)).toHaveAttribute('aria-activedescendant', 'row-1')
  await page.keyboard.press('Enter')
  await expect(row(page, 2)).toHaveAttribute('aria-selected', 'true')
  await expect(page).toHaveURL(/variant=2/)
  await page.keyboard.press('PageDown')
  await expect.poll(() => firstVisible(page)).toBeGreaterThan(15)
  await page.keyboard.press('PageUp')
  await expect.poll(() => firstVisible(page)).toBe(1)
  await page.keyboard.press('End')
  const count = Number(await grid(page).getAttribute('aria-rowcount')) - 1
  expect(count).toBeGreaterThan(15000)
  await expectInView(page, count)
  await page.keyboard.press('ArrowUp')
  await expect(grid(page)).toHaveAttribute('aria-activedescendant', `row-${count - 2}`)
  await page.keyboard.press('Home')
  await expectInView(page, 1)
})

test('reload a shared link', async ({ page, context }) => {
  await page.goto('/variants?dataset=many')
  await expectInView(page, 1)
  await header(page, 'Quality').getByRole('button').click()
  await expect(page).toHaveURL(/sort=qual/)
  await goToRow(page, 12000)
  await expectInView(page, 12000)
  await row(page, 12003).click()
  await expect(page).toHaveURL(/row=12000&variant=\d+/)
  const text = await row(page, 12003).textContent()
  const other = await context.newPage()
  await other.goto(page.url())
  await expectInView(other, 12003)
  await expect(row(other, 12003)).toHaveText(text!)
  await expect(row(other, 12003)).toHaveAttribute('aria-selected', 'true')
  await expect(header(other, 'Quality')).toHaveAttribute('aria-sort', 'ascending')
  expect(await firstVisible(other)).toBe(12000)
  expect(other.url()).toBe(page.url())
})

test.describe('five million rows', () => {
  test.beforeEach(async ({ page }) => {
    await simulateMillions(page)
    await page.goto('/variants?dataset=many')
    await expectInView(page, 1)
  })

  const expectRow = async (page: Page, number: number) => {
    await expectInView(page, number)
    const position = (number * 10).toLocaleString('en-US')
    await expect(row(page, number).getByRole('gridcell').first()).toHaveText(`chr1:${position}`)
  }

  test('the first, middle and last rows are reachable', async ({ page }) => {
    await expectRow(page, 1)
    for (const number of [2_500_000, MILLIONS, 1, 4_999_999, 1234567]) {
      await goToRow(page, number)
      await expectRow(page, number)
    }
    expect(await page.locator('.table-row').count()).toBeLessThan(MAX_DOM_ROWS)
  })

  test('the scrollbar reaches both ends', async ({ page }) => {
    const drag = (share: number) => grid(page).evaluate((element, part) => {
      element.scrollTop = part * (element.scrollHeight - element.clientHeight)
    }, share)
    await drag(0.5)
    await expect.poll(() => firstVisible(page)).toBeGreaterThan(2_490_000)
    expect(await firstVisible(page)).toBeLessThan(2_510_000)
    await drag(1)
    await expectRow(page, MILLIONS)
    await drag(0)
    await expectRow(page, 1)
  })

  test('the wheel and the keys move by single rows after a jump', async ({ page }) => {
    await goToRow(page, 3_000_000)
    await expectRow(page, 3_000_000)
    await grid(page).hover()
    await page.mouse.wheel(0, 56)
    await expect.poll(() => firstVisible(page)).toBe(3_000_002)
    await page.mouse.wheel(0, -28)
    await expect.poll(() => firstVisible(page)).toBe(3_000_001)
    // the scrollbar is adjusted when the table comes to rest, which must not move the rows
    await page.waitForTimeout(400)
    expect(await firstVisible(page)).toBe(3_000_001)
    await grid(page).focus()
    await page.keyboard.press('End')
    await expectRow(page, MILLIONS)
    await page.mouse.wheel(0, -28)
    await expect(readout(page)).toContainText('-4,999,999 of')
  })
})

test.describe('a busy server', () => {
  test.use({ expectedErrors: [/503/] })

  test('is asked again, and the user is told', async ({ page }) => {
    let refusals = 0
    await page.route('**/rows?*sort=*', async (route) => {
      if (refusals++ > 0) return route.fallback()
      return route.fulfill({ status: 503, headers: { 'Retry-After': '1' }, body: 'busy' })
    })
    await page.goto('/variants?dataset=many')
    await expectInView(page, 1)
    await header(page, 'Depth').getByRole('button').click()
    await expect(page.getByText('The server is busy. Trying again soon (attempt 2).')).toBeVisible()
    await expect(row(page, 1).getByRole('gridcell').nth(3)).toHaveText('5')
  })
})

test.describe('an error', () => {
  test.use({ expectedErrors: [/404/] })

  test('is explained', async ({ page }) => {
    await page.goto('/variants?dataset=nothing&flavor=raw')
    await expect(page.getByRole('alert')).toContainText('There is no dataset with this name.')
    await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible()
  })
})
