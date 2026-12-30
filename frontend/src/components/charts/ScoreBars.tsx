import type { Scores } from '../../api/types'
import { EMOTION_VIEW, scoredEmotions } from '../../lib/emotions'
import { formatScore } from '../../lib/text'

/** SVM scores, highest first, as bars on either side of zero. */
export function ScoreBars({ scores }: { scores: Scores }) {
  const rows = scoredEmotions(scores).map((emotion) => ({ emotion, score: scores[emotion]! })).sort((a, b) => b.score - a.score)
  const low = Math.min(-1, ...rows.map((r) => r.score))
  const high = Math.max(1, ...rows.map((r) => r.score))
  const at = (value: number) => ((value - low) / (high - low)) * 100
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">Score for each emotion, highest first</caption>
      <thead className="sr-only">
        <tr><th scope="col">Emotion</th><th scope="col">Bar</th><th scope="col">Score</th></tr>
      </thead>
      <tbody>
        {rows.map(({ emotion, score }) => (
          <tr key={emotion}>
            <th scope="row" className="w-24 py-2 text-left font-medium text-soft">{EMOTION_VIEW[emotion].label}</th>
            <td className="relative p-0" aria-hidden>
              <span className="absolute inset-y-0 w-px bg-muted/50" style={{ left: `${at(0)}%` }} />
              <span
                className={`absolute top-1/2 h-3 -translate-y-1/2 ${score < 0 ? 'rounded-l' : 'rounded-r'}`}
                style={{
                  left: `${at(Math.min(score, 0))}%`,
                  width: `${Math.abs(at(score) - at(0))}%`,
                  backgroundColor: EMOTION_VIEW[emotion].color,
                }}
              />
            </td>
            <td className="w-16 py-2 text-right tabular-nums">{formatScore(score)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
