import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, predictBatch } from '../api/client'
import { MAX_BATCH, type Prediction } from '../api/types'
import { type BatchRow, CsvError, columnNames, guessColumn, prepareRows, readCsv } from '../lib/csv'
import { saveFile } from '../lib/history'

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
}

const FRESH: Run = { state: 'ready', results: new Map(), rejected: new Map(), error: null }

/** Predicts a group. If the backend refuses it, halves it until only the refused rows are left out. */
async function predictRows(rows: BatchRow[], signal: AbortSignal): Promise<{ row: number; result: Prediction | string }[]> {
  try {
    const predictions = await predictBatch(rows.map((r) => r.text), signal)
    return rows.map((r, i) => ({ row: r.row, result: predictions[i]! }))
  } catch (cause) {
    if (!(cause instanceof ApiError) || cause.kind !== 'invalid_input') throw cause
    if (rows.length === 1) return [{ row: rows[0]!.row, result: 'Not accepted by the backend' }]
    const half = Math.ceil(rows.length / 2)
    return [...await predictRows(rows.slice(0, half), signal), ...await predictRows(rows.slice(half), signal)]
  }
}

export function useBatch(onConnectionProblem: () => void) {
  const [source, setSource] = useState<Source | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [reading, setReading] = useState(false)
  const [run, setRun] = useState<Run>(FRESH)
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
    const show = (state: Run['state'], error: ApiError | null = null) =>
      setRun({ state, results: new Map(results), rejected: new Map(rejected), error })
    if (waiting.length === 0) return show('done')
    show('running')
    try {
      for (let i = 0; i < waiting.length; i += MAX_BATCH) {
        const group = await predictRows(waiting.slice(i, i + MAX_BATCH), controller.signal)
        if (controller.signal.aborted) return
        for (const { row, result } of group) {
          if (typeof result === 'string') rejected.set(row, result)
          else results.set(row, result)
        }
        show(i + MAX_BATCH < waiting.length ? 'running' : 'done')
        if (i === 0 && run.error) onConnectionProblem() // it works again, so the status shown can be out of date
      }
      if (!source.sample) saveFile(source.name, [...results.values()], rows.length - results.size)
    } catch (cause) {
      if (controller.signal.aborted) return
      const error = cause instanceof ApiError ? cause : new ApiError('unexpected', 'Something went wrong.')
      show('failed', error)
      if (error.kind === 'offline' || error.kind === 'model_unavailable') onConnectionProblem()
    }
  }, [source, rows, run, valid, onConnectionProblem])

  const cancel = useCallback(() => {
    request.current?.abort()
    setRun((r) => (r.state === 'running' ? { ...r, state: 'stopped' } : r))
  }, [])

  return { source, fileError, reading, names, rows, valid, run, open, reset, configure, start, cancel }
}

export type BatchState = ReturnType<typeof useBatch>
