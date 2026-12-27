import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, predictBatch } from '../api/client'
import { MAX_BATCH, type Prediction } from '../api/types'
import { type BatchRow, CsvError, columnNames, guessColumn, prepareRows, readCsv } from '../lib/csv'
import { trustOf } from '../lib/emotions'
import { countEmotions, type EmotionCounts } from '../lib/history'
import { pause } from '../lib/pause'

interface Source {
  name: string
  grid: string[][]
  hasHeader: boolean
  column: number
  /** The built-in sample is only for trying the page, so it stays out of the history. */
  sample: boolean
}

interface Run {
  state: 'ready' | 'running' | 'stopped' | 'failed' | 'done'
  results: ReadonlyMap<number, Prediction>
  /** Rows the backend itself refused, with its reason. */
  rejected: ReadonlyMap<number, string>
  error: ApiError | null
  /** Seconds the run is pausing for, because the backend asked it to slow down. */
  waiting: number | null
}

const FRESH: Run = { state: 'ready', results: new Map(), rejected: new Map(), error: null, waiting: null }

/** How often one request is repeated after "too many requests", and the longest pause worth waiting for. */
const MAX_RETRIES = 3
const LONGEST_WAIT = 300

/** Sends one group, and waits as long as the backend asks when it is told to slow down. */
async function sendPatiently(texts: string[], signal: AbortSignal, onWait: (seconds: number | null) => void): Promise<Prediction[]> {
  for (let retries = 0; ; retries++) {
    try {
      return await predictBatch(texts, signal)
    } catch (cause) {
      if (!(cause instanceof ApiError) || cause.kind !== 'rate_limited') throw cause
      if (retries === MAX_RETRIES || cause.retryAfter > LONGEST_WAIT) throw cause
      onWait(cause.retryAfter)
      await pause(cause.retryAfter * 1000, signal)
      onWait(null)
    }
  }
}

type Send = (texts: string[]) => Promise<Prediction[]>
type Keep = (answers: [row: number, result: Prediction | string][]) => void

/**
 * Predicts a group. If the backend refuses it, halves it until only the refused rows are left out.
 * Every answer is kept as soon as it arrives, so a later failure never makes finished rows run again.
 */
async function predictRows(rows: BatchRow[], send: Send, keep: Keep): Promise<void> {
  let predictions: Prediction[]
  try {
    predictions = await send(rows.map((r) => r.text))
  } catch (cause) {
    if (!(cause instanceof ApiError) || cause.kind !== 'invalid_input') throw cause
    if (rows.length === 1) return keep([[rows[0]!.row, 'Not accepted by the backend']])
    const half = Math.ceil(rows.length / 2)
    await predictRows(rows.slice(0, half), send, keep)
    return predictRows(rows.slice(half), send, keep)
  }
  keep(rows.map((r, i) => [r.row, predictions[i]!]))
}

type SaveFile = (name: string, skipped: number, emotions: EmotionCounts) => Promise<void>

export function useBatch(onConnectionProblem: () => void, saveFile: SaveFile) {
  const [source, setSource] = useState<Source | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [reading, setReading] = useState(false)
  const [run, setRun] = useState<Run>(FRESH)
  /** Set when the results are ready but could not be added to the history. */
  const [unsaved, setUnsaved] = useState<{ error: ApiError; again: () => void } | null>(null)
  const request = useRef<AbortController | null>(null)
  const opening = useRef(0)
  useEffect(() => () => request.current?.abort(), [])

  const names = useMemo(() => (source ? columnNames(source.grid, source.hasHeader) : []), [source])
  const rows = useMemo(() => (source ? prepareRows(source.grid, source.hasHeader, source.column) : []), [source])
  const valid = useMemo(() => rows.filter((r) => r.problem === null), [rows])

  const reset = useCallback(() => {
    request.current?.abort()
    opening.current++
    setSource(null)
    setFileError(null)
    setReading(false)
    setRun(FRESH)
    setUnsaved(null)
  }, [])

  const open = useCallback(async (file: File, sample = false) => {
    reset()
    const turn = opening.current
    setReading(true)
    try {
      const grid = await readCsv(file)
      if (turn === opening.current) setSource({ name: file.name, grid, hasHeader: true, column: guessColumn(grid), sample })
    } catch (cause) {
      if (turn === opening.current) setFileError(cause instanceof CsvError ? cause.message : 'The file could not be read.')
    }
    if (turn === opening.current) setReading(false)
  }, [reset])

  /** Results belong to one column, so choosing another starts again. */
  const configure = useCallback((change: Partial<Pick<Source, 'hasHeader' | 'column'>>) => {
    request.current?.abort()
    setSource((s) => s && { ...s, ...change })
    setRun(FRESH)
    setUnsaved(null)
  }, [])

  /** Starts, or carries on with the rows that have no result yet. */
  const start = useCallback(async () => {
    if (!source) return
    const controller = new AbortController()
    request.current?.abort()
    request.current = controller
    const results = new Map(run.results)
    const rejected = new Map(run.rejected)
    const waiting = valid.filter((r) => !results.has(r.row) && !rejected.has(r.row))
    const show = (state: Run['state'], error: ApiError | null = null, pausing: number | null = null) =>
      setRun({ state, results: new Map(results), rejected: new Map(rejected), error, waiting: pausing })
    const send: Send = (texts) => sendPatiently(texts, controller.signal, (seconds) => {
      if (!controller.signal.aborted) show('running', null, seconds)
    })
    const keep: Keep = (answers) => {
      if (controller.signal.aborted) return
      for (const [row, result] of answers) {
        if (typeof result === 'string') rejected.set(row, result)
        else results.set(row, result)
      }
      show('running')
    }
    if (waiting.length === 0) return show('done')
    show('running')
    try {
      for (let i = 0; i < waiting.length; i += MAX_BATCH) {
        await predictRows(waiting.slice(i, i + MAX_BATCH), send, keep)
        if (controller.signal.aborted) return
        if (i === 0 && run.error) onConnectionProblem() // it works again, so the status shown can be out of date
      }
      show('done')
      if (!source.sample) {
        const emotions = countEmotions([...results.values()].map((p) => ({ emotion: p.emotion, trust: trustOf(p) })))
        const save = async () => {
          setUnsaved(null)
          try {
            await saveFile(source.name, rows.length - results.size, emotions)
          } catch (cause) {
            if (controller.signal.aborted) return // another file is open by now
            setUnsaved({ error: cause instanceof ApiError ? cause : new ApiError('unexpected', 'Something went wrong.'), again: () => void save() })
          }
        }
        await save()
      }
    } catch (cause) {
      if (controller.signal.aborted) return
      const error = cause instanceof ApiError ? cause : new ApiError('unexpected', 'Something went wrong.')
      show('failed', error)
      if (error.kind === 'offline' || error.kind === 'model_unavailable') onConnectionProblem()
    }
  }, [source, rows, run, valid, onConnectionProblem, saveFile])

  const cancel = useCallback(() => {
    request.current?.abort()
    setRun((r) => (r.state === 'running' ? { ...r, state: 'stopped', waiting: null } : r))
  }, [])

  return { source, fileError, reading, names, rows, valid, run, unsaved, open, reset, configure, start, cancel }
}

export type BatchState = ReturnType<typeof useBatch>
