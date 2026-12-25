import { expect, test } from 'vitest'
import { trustOf } from '../src/lib/emotions'
import { close, happy, negated, unknown } from './fixtures'

test('each kind of result gets its own badge', () => {
  expect([happy, negated, close, unknown].map(trustOf)).toEqual(['confident', 'negated', 'uncertain', 'uncertain'])
})

test('another doubt outranks negation', () => {
  expect(trustOf({ ...close, uncertainty_reasons: ['low_margin', 'possible_negation'], warnings: ['possible_negation'] })).toBe('uncertain')
})

test('a doubtful status is never shown as confident, whatever the reason', () => {
  expect(trustOf({ ...happy, status: 'uncertain' })).toBe('uncertain')
})
