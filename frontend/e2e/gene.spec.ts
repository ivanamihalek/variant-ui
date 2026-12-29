import { expect, type Page } from '@playwright/test'
import { test } from './console'

const details = (page: Page) => page.getByRole('region', { name: 'Details of the selected variant' })
const geneLink = (page: Page) => details(page).getByRole('link', { name: 'Show where it falls in the gene' })
const track = (page: Page) => page.getByTestId('gene-track')
const place = (page: Page) => page.getByTestId('place')
const structure = (page: Page) => page.getByRole('region', { name: 'Protein structure' })
const row = (page: Page, number: number) => page.locator(`#row-${number - 1}`)
const back = (page: Page) => page.getByRole('link', { name: 'Back to the table' })

const openGene = (page: Page, id: number) => page.goto(`/gene?dataset=gene_demo&flavor=annotated&variant=${id}`)

async function openTable(page: Page, query: string): Promise<void> {
  await page.goto(`/variants?dataset=${query}`)
  await expect(page.locator('.table-row[aria-busy="false"]').first()).toBeVisible()
}

test('from the side panel to the gene', async ({ page }) => {
  await openTable(page, 'gene_demo')
  await row(page, 3).click()
  await geneLink(page).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Gene FAKE51')
  await expect(place(page)).toHaveText('This variant lies in exon 2 of 4, in the part that codes for the protein.')
  await expect(details(page)).toBeHidden()
  await expect(track(page).locator('rect.exon')).toHaveCount(4)
  await expect(track(page).locator('rect.coding')).toHaveCount(4)
  // not the chosen one, and not the one outside the transcript
  await expect(page.getByTestId('others')).toContainText('without the filters of the table: 4.')
  await expect(page.getByTestId('other-variant')).toHaveCount(4)
  await page.getByText('List of the other variants').click()
  await expect(page.getByRole('cell', { name: 'chr1:1,006,000 T>TA' })).toBeVisible()
  await expect(page.getByTestId('match')).toBeEmpty()
  await expect(structure(page)).toContainText('planned')
  await expect(structure(page).getByRole('link')).toHaveAttribute('href', /^https:\/\/www\.uniprot\.org\//)
})

for (const way of ['link', 'browser']) {
  test(`the way back keeps the place in the table, by ${way}`, async ({ page }) => {
    await openTable(page, 'many&sort=qual&descending=true&type=snv&row=3000')
    await row(page, 3005).click()
    const summary = details(page).getByTestId('summary')
    await expect(summary).toBeVisible()
    const state = async () => ({ rows: await page.getByTestId('readout').textContent(), summary: await summary.textContent() })
    const before = await state()
    // at once, before the address of the table has been brought up to date
    await geneLink(page).click()
    await expect(page.getByTestId('no-gene')).toContainText('gene_demo.gff3')
    if (way === 'link') await back(page).click()
    else await page.goBack()
    await expect(row(page, 3005)).toHaveAttribute('aria-selected', 'true')
    await expect(summary).toBeVisible()
    await expect.poll(state).toEqual(before)
    await expect(page).toHaveURL(/sort=qual&descending=true.*type=snv/)
  })
}

test('from a shared link back to the table', async ({ page }) => {
  await openGene(page, 8)
  await back(page).click()
  await expect(row(page, 8)).toHaveAttribute('aria-selected', 'true')
  await expect(details(page).getByTestId('summary')).toContainText('FAKE52')
})

test('a gene on the reverse strand, in another version', async ({ page }) => {
  await openGene(page, 8)
  await expect(place(page)).toContainText('in exon 1 of 3')
  await expect(page.getByTestId('match')).toContainText('ENST00000000052.1')
  await expect(page.getByText('ENST00000000052.3 (MANE Select)')).toBeVisible()
  // exon 1 is on the right
  const chosen = (await page.getByTestId('chosen-variant').boundingBox())!
  const box = (await track(page).boundingBox())!
  expect(chosen.x).toBeGreaterThan(box.x + box.width / 2)
})

test('true scale makes exons narrower', async ({ page }) => {
  await openGene(page, 4)
  await expect(place(page)).toContainText('in intron 2 of 3, 3,851 bases from the nearest exon')
  await expect(structure(page)).toHaveCount(0)
  const width = async () => Number(await track(page).locator('rect.exon').first().getAttribute('width'))
  const before = await width()
  await page.getByLabel('True scale').check()
  await expect.poll(width).toBeLessThan(before / 5)
})

test('a variant outside, and a noncoding gene', async ({ page }) => {
  await openGene(page, 6)
  await expect(place(page)).toContainText('outside the transcript, 1,000 bases after its end')
  await openGene(page, 9)
  await expect(place(page)).toContainText('does not code for a protein')
  await expect(track(page).locator('rect.exon')).toHaveCount(1)
  await expect(track(page).locator('rect.coding')).toHaveCount(0)
  await expect(page.getByTestId('others')).toContainText('no other variants')
})

test('missing gene models are explained', async ({ page }) => {
  await openTable(page, 'tumor_only&variant=1')
  await geneLink(page).click()
  await expect(page.getByTestId('no-gene')).toContainText('no gene models for GRCh37')
  await expect(page.getByTestId('no-gene')).toContainText('variant-ui genes --build GRCh37')
  await expect(track(page)).toHaveCount(0)
})

test('without a gene there is no link', async ({ page }) => {
  await openTable(page, 'germline_grch37&variant=1')
  await expect(details(page).getByTestId('summary')).toBeVisible()
  await expect(geneLink(page)).toHaveCount(0)
})

test('help opens at the gene topic', async ({ page }) => {
  await openGene(page, 3)
  await expect(track(page)).toBeVisible()
  await page.keyboard.press('?')
  await expect(page.getByRole('article').getByRole('heading', { level: 1 })).toHaveText('Gene view')
  await page.keyboard.press('Escape')
  await expect(track(page)).toBeVisible()
})
