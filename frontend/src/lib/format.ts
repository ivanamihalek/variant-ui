/** Numbers for people: two decimals, thousands separated by commas, exponents for very small and very large values. */

const EXPONENT_BELOW = 0.01
const EXPONENT_FROM = 1e6
const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const decimal = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function formatInteger(value: number): string {
  return whole.format(value)
}

export function formatFloat(value: number): string {
  const size = Math.abs(value)
  if (size !== 0 && (size < EXPONENT_BELOW || size >= EXPONENT_FROM)) {
    // 3.20e-5 becomes 3.20e-05
    return value.toExponential(2).replace(/e([+-])(?=\d$)/, 'e$1' + '0')
  }
  return decimal.format(value)
}

export function truncate(text: string, length: number): string {
  return text.length > length ? `${text.slice(0, length)}…` : text
}

/** "rows 1,200-1,240 of 4,812,334". The rows are counted from 0 here, and from 1 in the text. */
export function formatRowRange(first: number, last: number, total: number): string {
  if (total === 0) return 'no rows'
  return `rows ${formatInteger(first + 1)}-${formatInteger(last + 1)} of ${formatInteger(total)}`
}
