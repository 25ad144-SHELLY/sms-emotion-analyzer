import { EMOTIONS } from '../../api/types'
import { EMOTION_VIEW } from '../../lib/emotions'
import type { EmotionCounts } from '../../lib/history'

/** Messages per emotion, most common first. The faded part of each bar needs a second look. */
export function EmotionBars({ counts }: { counts: EmotionCounts }) {
  const rows = EMOTIONS.map((emotion) => ({ emotion, ...counts[emotion] })).sort((a, b) => b.count - a.count)
  const most = Math.max(1, ...rows.map((r) => r.count))
  return (
    <table className="w-full self-start text-sm">
      <caption className="sr-only">Messages for each emotion</caption>
      <thead className="sr-only"><tr><th scope="col">Emotion</th><th scope="col">Bar</th><th scope="col">Messages</th></tr></thead>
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
            <td className="w-32 py-2.5 pl-4 text-right tabular-nums">
              {count.toLocaleString('en')}
              {count > sure && <span className="text-muted"> ({(count - sure).toLocaleString('en')} unsure)</span>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
