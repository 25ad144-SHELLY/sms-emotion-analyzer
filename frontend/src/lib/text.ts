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

const dateTime = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export function formatTime(at: number): string {
  return dateTime.format(at)
}
