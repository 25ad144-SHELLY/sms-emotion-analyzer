import { expect, test, vi } from 'vitest'
import { explain, getHealth, predict, predictBatch } from '../src/api/client'
import type { Explanation } from '../src/api/types'
import replies from './explain-replies.json'
import { close, happy, healthy, json, negated, unknown } from './fixtures'

const real = Object.values(replies) as unknown as Explanation[]
const answer = (body: unknown) => vi.stubGlobal('fetch', vi.fn(async () => json(body)))
const refused = { name: 'ApiError', kind: 'incompatible' }

test('accepts real replies, and fields it does not know', async () => {
  for (const reply of real) {
    answer({ ...reply, added_later: 1 })
    expect(await explain('hi')).toMatchObject(reply)
  }
  for (const reply of [happy, close, negated, unknown]) {
    answer(reply)
    expect(await predict('hi')).toEqual(reply)
  }
})

test.each(Object.keys(real[0]!))('an explanation without a usable %s is refused', async (field) => {
  for (const value of [undefined, null, 'x!', [null], {}]) {
    if (field === 'model_input' && value === 'x!') continue // any text is fine there
    answer({ ...real[0], [field]: value })
    await expect(explain('hi')).rejects.toMatchObject(refused)
  }
})

test.each([
  ['no scores', { ...happy, scores: { joy: 1 } }], ['a new emotion', { ...happy, emotion: 'disgust' }],
  ['a new reason', { ...happy, uncertainty_reasons: ['sarcasm'] }],
  ['a probability', { ...happy, confidence: { ...happy.confidence, is_probability: true } }], ['nothing', null], ['a list', []],
])('a prediction with %s is refused', async (_name, body) => {
  answer(body)
  await expect(predict('hi')).rejects.toMatchObject(refused)
})

test('checks every item of a batch, and the health reply', async () => {
  answer({ count: 2, results: [{ ...happy, index: 0 }, { ...happy, index: 1, emotion: undefined }] })
  await expect(predictBatch(['a', 'b'])).rejects.toMatchObject(refused)
  answer({ count: 1, results: [{ ...happy, index: 0 }] })
  await expect(predictBatch(['a', 'b'])).rejects.toMatchObject({ kind: 'unexpected' })
  answer({ ...healthy, status: 'fine' })
  await expect(getHealth()).rejects.toMatchObject(refused)
})
