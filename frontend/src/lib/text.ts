/** Counts characters the way the Python backend does, so an emoji is one character and not two. */
export function charCount(text: string): number {
  let count = 0
  for (const _ of text) count++
  return count
}

/** Matches Python's idea of blank text, which includes a few control characters. */
export function isBlank(text: string): boolean {
  // oxlint-disable-next-line no-control-regex
  return /^[\s\x1c-\x1f\x85]*$/.test(text)
}

const formatter = new Intl.NumberFormat('en', {
  minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: 'negative',
})

export function formatScore(value: number): string {
  return formatter.format(value).replace('-', '\u2212')
}

const signed = new Intl.NumberFormat('en', {
  minimumFractionDigits: 4, maximumFractionDigits: 4, signDisplay: 'exceptZero',
})

/** Four decimals with a plus or minus sign, for contributions. */
export function formatContribution(value: number): string {
  return signed.format(value).replace('-', '\u2212')
}

const parts = { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' } as const
const dateTime = new Intl.DateTimeFormat('en-GB', parts)
const withYear = new Intl.DateTimeFormat('en-GB', { ...parts, year: 'numeric' })

/** Shows the year only when it is not the current one. */
export function formatTime(at: number): string {
  return (new Date(at).getFullYear() === new Date().getFullYear() ? dateTime : withYear).format(at)
}

const localTimestampParts = {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit',
} as const
const localDateTime = new Intl.DateTimeFormat(undefined, localTimestampParts)
const localDateTimeWithYear = new Intl.DateTimeFormat(undefined, { ...localTimestampParts, year: 'numeric' })

/** Formats an ISO string or epoch timestamp in the user's local timezone. Returns null when missing. */
export function formatLocalTimestamp(value: string | number | null | undefined): string | null {
  if (value === null || value === undefined) return null
  const ms = typeof value === 'number' ? value : Date.parse(value)
  if (Number.isNaN(ms)) return null
  return (new Date(ms).getFullYear() === new Date().getFullYear() ? localDateTime : localDateTimeWithYear).format(ms)
}

const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 1 })

/** A part of a number of messages. Never use it for scores or margins, which are not probabilities. */
export function formatShare(part: number, total: number): string {
  if (part > 0 && part / total < 0.0005) return '<0.1%'
  if (part < total && part / total >= 0.9995) return '>99.9%'
  return percent.format(total === 0 ? 0 : part / total)
}

/** For searching: ignores case and the difference between curly and plain apostrophes. */
export function searchable(text: string): string {
  return text.normalize('NFC').toLowerCase().replace(/[\u2018\u2019]/g, "'")
}
