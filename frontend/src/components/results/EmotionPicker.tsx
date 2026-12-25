import { type Emotion, EMOTIONS } from '../../api/types'
import { EMOTION_VIEW } from '../../lib/emotions'

export function EmotionPicker({ value, predicted, onChange }: { value: Emotion; predicted: Emotion; onChange: (e: Emotion) => void }) {
  return (
    <div role="group" aria-label="Show contributions for" className="flex flex-wrap gap-2">
      {EMOTIONS.map((emotion) => (
        <button
          key={emotion} type="button" aria-pressed={emotion === value} onClick={() => onChange(emotion)}
          className={`rounded-lg border px-3 py-1.5 text-sm transition-colors ${
            emotion === value ? 'border-violet bg-raised font-medium text-ink' : 'border-line text-soft hover:border-violet/60 hover:text-ink'}`}
        >
          {EMOTION_VIEW[emotion].label}
          {emotion === predicted && <>{' '}<span className="font-normal text-muted">(predicted)</span></>}
        </button>
      ))}
    </div>
  )
}
