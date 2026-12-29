import { expect, test } from 'vitest'
import { formatFloat, formatInteger, formatRowRange, truncate } from './format'

test.each([
  [0, '0.00'], [43, '43.00'], [0.454545, '0.45'], [0.01, '0.01'], [0.00412, '4.12e-03'], [0.000032, '3.20e-05'],
  [1.5e-12, '1.50e-12'], [-0.001, '-1.00e-03'], [1234.5, '1,234.50'], [2500000, '2.50e+06'],
])('formats %d as %s', (value, text) => expect(formatFloat(value)).toBe(text))

test('separates thousands', () => expect(formatInteger(4812334)).toBe('4,812,334'))

test('truncates only long text', () => {
  expect(truncate('ACGT', 4)).toBe('ACGT')
  expect(truncate('ACGTA', 4)).toBe('ACGT…')
})

test('describes the visible rows', () => {
  expect(formatRowRange(1199, 1239, 4812334)).toBe('rows 1,200-1,240 of 4,812,334')
  expect(formatRowRange(0, -1, 0)).toBe('no rows')
})
