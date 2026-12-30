import Papa from 'papaparse'
import { type Emotion, MAX_TEXT_CHARS, type Prediction } from '../api/types'
import { listedEmotions } from './emotions'
import { charCount, isBlank } from './text'

export const MAX_ROWS = 5000
const MAX_BYTES = 10 * 1024 * 1024

/** A problem with the file that the person can fix. The message is shown as it is. */
export class CsvError extends Error {}

export interface BatchRow {
  /** Row number as a spreadsheet shows it, counting from 1 and including the header. */
  row: number
  cells: string[]
  text: string
  /** Why the row can't be sent, or null if it can. */
  problem: string | null
}

export async function readCsv(file: File): Promise<string[][]> {
  if (file.size > MAX_BYTES) throw new CsvError('The file is larger than 10 MB. Split it into smaller files.')
  const bytes = new Uint8Array(await file.arrayBuffer())
  if (bytes[0] === 0x50 && bytes[1] === 0x4b) {
    throw new CsvError('This is an Excel workbook, not a CSV file. In Excel, save it as “CSV UTF-8”.')
  }
  let content: string
  try {
    content = new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    throw new CsvError('The file is not saved as UTF-8. In Excel, save it again as “CSV UTF-8”.')
  }
  return parseCsv(content)
}

export function parseCsv(content: string): string[][] {
  if (isBlank(content)) throw new CsvError('The file is empty.')
  // With one column there is no separator to find, and commas inside messages must not be mistaken for one.
  const firstLine = content.split(/\r?\n/, 1)[0]!
  const delimiter = /[,;\t|]/.test(firstLine) ? '' : '\x1f'
  const { data, errors } = Papa.parse<string[]>(content, { delimiter, delimitersToGuess: [',', ';', '\t', '|'] })
  const quote = errors.find((e) => e.type === 'Quotes')
  if (quote) throw new CsvError(`The quotation marks around row ${(quote.row ?? 0) + 1} don’t match. Fix that row and try again.`)
  while (data.length > 0 && data.at(-1)!.every(isBlank)) data.pop()
  if (data.filter((cells) => !cells.every(isBlank)).length > MAX_ROWS + 1) {
    throw new CsvError(`The file has more than ${MAX_ROWS.toLocaleString('en')} rows. Split it into smaller files.`)
  }
  return data
}

export function columnNames(grid: string[][], hasHeader: boolean): string[] {
  const width = grid[0]?.length ?? 0
  return Array.from({ length: width }, (_, i) => (hasHeader && grid[0]![i]!.trim()) || `Column ${i + 1}`)
}

/** Prefers a column named like a message, then the column with the most text. */
export function guessColumn(grid: string[][]): number {
  const named = grid[0]!.findIndex((name) => /^(text|message|messages|sms|body|content)$/i.test(name.trim()))
  if (named >= 0) return named
  const sizes = grid[0]!.map((_, i) => grid.slice(1, 101).reduce((n, cells) => n + (cells[i]?.length ?? 0), 0))
  return sizes.indexOf(Math.max(...sizes))
}

export function prepareRows(grid: string[][], hasHeader: boolean, column: number): BatchRow[] {
  const width = grid[0]?.length ?? 0
  return grid
    .map((cells, i) => ({ cells, row: i + 1 }))
    .slice(hasHeader ? 1 : 0)
    .filter(({ cells }) => !cells.every(isBlank))
    .map(({ cells, row }) => {
      const text = cells[column] ?? ''
      let problem: string | null = null
      // Extra cells usually mean an unquoted comma, so the message itself would be cut short.
      if (cells.slice(width).some((c) => !isBlank(c))) problem = 'Has more columns than the first row'
      else if (isBlank(text)) problem = 'No message'
      else if (charCount(text) > MAX_TEXT_CHARS) problem = `Longer than ${MAX_TEXT_CHARS.toLocaleString('en')} characters`
      return { row, cells, text, problem }
    })
}

const resultColumns = (emotions: readonly Emotion[]) => [
  'emotion', 'runner_up', 'status', 'margin', 'threshold', 'uncertainty_reasons', 'warnings',
  ...emotions.map((e) => `score_${e}`), 'note',
].map((name) => `emotis_${name}`)

/** The original columns followed by the results. Every original row is kept, in order. */
export function buildCsv(
  names: string[], rows: BatchRow[], results: ReadonlyMap<number, Prediction>, rejected: ReadonlyMap<number, string>,
): string {
  const emotions = listedEmotions([...results.values()].some((p) => p.scores.neutral !== undefined))
  const added = resultColumns(emotions)
  const width = Math.max(names.length, ...rows.map((r) => r.cells.length))
  const original = Array.from({ length: width }, (_, i) => names[i] ?? `Column ${i + 1}`)
  const data = rows.map((r) => {
    const cells = Array.from({ length: width }, (_, i) => r.cells[i] ?? '')
    const p = results.get(r.row)
    if (!p) {
      const reason = r.problem ?? rejected.get(r.row)
      return [...cells, ...added.slice(1).map(() => ''), reason ? `Skipped: ${reason}` : 'Not analyzed']
    }
    return [
      ...cells, p.emotion, p.runner_up, p.status, p.confidence.margin, p.confidence.threshold,
      p.uncertainty_reasons.join(' '), p.warnings.join(' '), ...emotions.map((e) => p.scores[e] ?? ''), '',
    ]
  })
  // escapeFormulae puts an apostrophe before text such as "=1+1", so a spreadsheet can't run it. Numbers are untouched.
  // Our own pattern is needed: the library's default misses text with more than one line.
  return '\uFEFF' + Papa.unparse({ fields: [...original, ...added], data }, { escapeFormulae: /^[=+\-@\t\r]/, newline: '\r\n' })
}

export function download(name: string, content: string, type = 'text/csv'): void {
  const url = URL.createObjectURL(new Blob([content], { type: `${type};charset=utf-8` }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  // Some browsers start reading the file a moment after the click.
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
