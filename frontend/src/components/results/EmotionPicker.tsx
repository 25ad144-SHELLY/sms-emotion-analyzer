import type { Emotion } from '../../api/types'
import { EMOTION_VIEW } from '../../lib/emotions'

export function EmotionPicker({ emotions, value, predicted, onChange }: { emotions: Emotion[]; value: Emotion; predicted: Emotion; onChange: (e: Emotion) => void }) {
  return (
    <div role="group" aria-label="Show contributions for" className="flex flex-wrap gap-2">
      {emotions.map((emotion) => (
        <button
          key={emotion} type="button" aria-pressed={emotion === value} onClick={() => onChange(emotion)}
          className={`rounded-lg border px-3 py-1.5 text-sm transition-colors ${
            emotion === value ? 'border-accent bg-raised font-medium text-ink' : 'border-line text-soft hover:border-accent/60 hover:text-ink'}`}
        >
          {EMOTION_VIEW[emotion].label}
          {emotion === predicted && <>{' '}<span className="font-normal text-muted">(predicted)</span></>}
        </button>
      ))}
    </div>
  )
}
