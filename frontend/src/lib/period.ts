import type { SavedHistory } from './history'

export type Period = 'all' | '7' | '30' | '90' | 'custom'
/** Whole local days: `from` is included and `to` is not. */
export interface Range { from: Date; to: Date }

const day = (at: Date | number, add = 0) => {
  const d = new Date(at)
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() + add)
}

export function lastDays(days: number, now = new Date()): Range {
  return { from: day(now, 1 - days), to: day(now, 1) }
}

/** Everything saved, but never less than two weeks, so that a new history still has a readable chart. */
export function allTime({ messages, files }: SavedHistory, now = new Date()): Range {
  const times = [...messages, ...files].map((entry) => entry.at)
  return {
    from: day(Math.min(day(now, -13).getTime(), ...times)),
    to: day(Math.max(now.getTime(), ...times), 1),
  }
}

/** The value of a date field for a day. */
export function toField(d: Date): string {
  return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((v) => String(v).padStart(2, '0')).join('-')
}

function fromField(value: string): Date | null {
  const [year, month, date] = value.split('-').map(Number)
  // While a year is being typed, the field reports values such as 0002.
  return /^20\d\d-\d\d-\d\d$/.test(value) ? new Date(year!, month! - 1, date!) : null
}

/** Both days are included. Null while a date is missing or the order is wrong. */
export function customRange(from: string, to: string): Range | null {
  const start = fromField(from)
  const end = fromField(to)
  return start && end && start <= end ? { from: start, to: day(end, 1) } : null
}

export function within<T extends SavedHistory>(history: T, { from, to }: Range): T {
  const inside = ({ at }: { at: number }) => at >= from.getTime() && at < to.getTime()
  return { ...history, messages: history.messages.filter(inside), files: history.files.filter(inside) }
}

export type Unit = 'day' | 'week' | 'month' | 'year'

export function unitFor({ from, to }: Range): Unit {
  const days = (to.getTime() - from.getTime()) / 86_400_000
  return days <= 32 ? 'day' : days <= 190 ? 'week' : days <= 1100 ? 'month' : 'year'
}

const NEXT: Record<Unit, (d: Date) => Date> = {
  day: (d) => day(d, 1),
  week: (d) => day(d, 8 - (d.getDay() || 7)), // the next Monday
  month: (d) => new Date(d.getFullYear(), d.getMonth() + 1, 1),
  year: (d) => new Date(d.getFullYear() + 1, 0, 1),
}

/** The first day of each bar in a chart. The first and last bar can be cut short by the range. */
export function steps({ from, to }: Range, unit: Unit): Date[] {
  const list: Date[] = []
  for (let d = from; d < to; d = NEXT[unit](d)) list.push(d)
  return list
}
