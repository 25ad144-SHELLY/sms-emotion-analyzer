import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { isPrediction, isSavedHistory } from '../src/api/check'
import type { Prediction } from '../src/api/types'
import { EmotionResult } from '../src/components/results/EmotionResult'
import { ResultTable } from '../src/components/results/ResultTable'
import { formatLocalTimestamp } from '../src/lib/text'

const BASE_PREDICTION: Prediction = {
  emotion: 'joy',
  runner_up: 'love',
  status: 'confident',
  uncertainty_reasons: [],
  warnings: [],
  confidence: { margin: 1.5, threshold: 0.5, is_probability: false },
  scores: { sadness: -1, joy: 2, love: 0.5, anger: -1, fear: -1, surprise: -1 },
  received_at: null,
  analyzed_at: null,
}

describe('prediction timestamps', () => {
  it('formats valid timestamps in local timezone and returns null for missing values', () => {
    expect(formatLocalTimestamp(null)).toBeNull()
    expect(formatLocalTimestamp(undefined)).toBeNull()
    const iso = '2026-06-15T10:15:30.000Z'
    const formatted = formatLocalTimestamp(iso)
    expect(formatted).toBeTruthy()
    expect(formatted).toBe(formatLocalTimestamp(Date.parse(iso)))
  })

  it('validates optional received_at and analyzed_at fields', () => {
    expect(isPrediction(BASE_PREDICTION)).toBe(true)
    expect(isPrediction({
      ...BASE_PREDICTION,
      received_at: '2026-06-15T10:15:30Z',
      analyzed_at: '2026-06-15T10:15:31Z',
    })).toBe(true)
    expect(isPrediction({ ...BASE_PREDICTION, received_at: 'not-a-date' })).toBe(false)
    expect(isSavedHistory({
      saving: true,
      messages: [{
        id: '1', created_at: '2026-06-15T10:15:30Z', received_at: null, analyzed_at: null,
        text: 'hello', emotion: 'joy', trust: 'confident', margin: 1.5,
      }],
      files: [],
    })).toBe(true)
    expect(isSavedHistory({
      saving: true,
      messages: [{
        id: '1', created_at: '2026-06-15T10:15:30Z', received_at: 'bad', analyzed_at: null,
        text: 'hello', emotion: 'joy', trust: 'confident', margin: 1.5,
      }],
      files: [],
    })).toBe(false)
  })

  it('shows Received and Analyzed on EmotionResult only when present', () => {
    const { rerender } = render(<EmotionResult prediction={BASE_PREDICTION} text="I am happy" />)
    expect(screen.queryByText(/Received:/)).toBeNull()
    expect(screen.queryByText(/Analyzed:/)).toBeNull()

    rerender(
      <EmotionResult
        prediction={{
          ...BASE_PREDICTION,
          received_at: '2026-06-15T10:15:30Z',
          analyzed_at: '2026-06-15T10:15:31Z',
        }}
        text="I am happy"
      />,
    )
    expect(screen.getByText(/Received:/)).toBeInTheDocument()
    expect(screen.getByText(/Analyzed:/)).toBeInTheDocument()
  })

  it('shows row timestamps in ResultTable only when present', () => {
    render(
      <MemoryRouter>
        <ResultTable
          labelTitle="Time"
          labelWidth="w-32"
          items={[
            { id: 'old', label: '1 Jan', text: 'historical message', emotion: 'joy', trust: 'confident', margin: 1.5, receivedAt: null, analyzedAt: null },
            {
              id: 'new', label: '2 Jan', text: 'recent message', emotion: 'sadness', trust: 'uncertain', margin: 0.2,
              receivedAt: '2026-06-15T10:15:30Z', analyzedAt: '2026-06-15T10:15:31Z',
            },
          ]}
        />
      </MemoryRouter>,
    )
    expect(screen.getAllByText(/Received:/)).toHaveLength(1)
    expect(screen.getAllByText(/Analyzed:/)).toHaveLength(1)
  })
})
