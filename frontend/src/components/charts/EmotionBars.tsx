import { EMOTION_VIEW, listedEmotions } from '../../lib/emotions'
import type { EmotionCounts } from '../../lib/history'
import { formatShare } from '../../lib/text'

/** Messages per emotion with their share of the total, most common first. The faded part of each bar needs a second look. */
export function EmotionBars({ counts }: { counts: EmotionCounts }) {
  const rows = listedEmotions(counts.neutral.count > 0).map((emotion) => ({ emotion, ...counts[emotion] })).sort((a, b) => b.count - a.count)
  const total = rows.reduce((sum, r) => sum + r.count, 0)
  const most = Math.max(1, ...rows.map((r) => r.count))
  return (
    <table className="w-full self-start text-sm">
      <caption className="sr-only">Messages for each emotion</caption>
      <thead className="sr-only"><tr><th scope="col">Emotion</th><th scope="col">Bar</th><th scope="col">Messages and share</th></tr></thead>
      <tbody>
        {rows.map(({ emotion, count, sure }) => (
          <tr key={emotion}>
            <th scope="row" className="w-24 py-2.5 text-left font-medium text-soft">{EMOTION_VIEW[emotion].label}</th>
            <td aria-hidden>
              <span className="flex h-3 gap-0.5">
                {sure > 0 && <span className="rounded-sm" style={{ width: `${(sure / most) * 100}%`, backgroundColor: EMOTION_VIEW[emotion].color }} />}
                {count > sure && <span className="rounded-sm opacity-40" style={{ width: `${((count - sure) / most) * 100}%`, backgroundColor: EMOTION_VIEW[emotion].color }} />}
              </span>
            </td>
            <td className="w-32 py-2 pl-4 text-right tabular-nums">
              {count.toLocaleString('en')} <span className="ml-1.5 inline-block min-w-12 text-soft">{formatShare(count, total)}</span>
              {count > sure && <span className="block text-xs text-muted">{(count - sure).toLocaleString('en')} unsure</span>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
