import { useEffect, useRef } from 'react'
import { type Emotion, EMOTIONS, type Prediction } from '../../api/types'
import { EMOTION_VIEW, trustOf } from '../../lib/emotions'
import { formatScore } from '../../lib/text'
import { Face } from './Face'

const FAR = 41 // distance from the centre, as a share of the stage
const NEAR = 32

/** The higher an emotion's score, the closer it moves to the face. */
function distances(scores: Prediction['scores'] | undefined): Record<Emotion, number> {
  const values = scores ? EMOTIONS.map((e) => scores[e]) : [0]
  const low = Math.min(...values)
  const range = Math.max(...values) - low || 1
  return Object.fromEntries(EMOTIONS.map((e) => [e, scores ? FAR - ((scores[e] - low) / range) * (FAR - NEAR) : FAR - 2])) as Record<Emotion, number>
}

interface Props {
  prediction: Prediction | null
  busy: boolean
  onPick: (emotion: Emotion) => void
}

export function EmotionStage({ prediction, busy, onPick }: Props) {
  const stage = useRef<HTMLDivElement>(null)

  // The eyes follow the mouse. Set directly on the element, so that moving the mouse does not render the page again.
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const follow = (e: PointerEvent) => {
      const box = stage.current?.getBoundingClientRect()
      if (!box || e.pointerType !== 'mouse') return
      const x = e.clientX - box.left - box.width / 2
      const y = e.clientY - box.top - box.height / 2
      const reach = 5 / Math.max(150, Math.hypot(x, y))
      stage.current!.style.setProperty('--look-x', `${x * reach}px`)
      stage.current!.style.setProperty('--look-y', `${y * reach}px`)
    }
    window.addEventListener('pointermove', follow)
    return () => window.removeEventListener('pointermove', follow)
  }, [])

  const distance = distances(prediction?.scores)
  const color = prediction && !busy ? EMOTION_VIEW[prediction.emotion].color : 'var(--color-violet)'
  return (
    <div className="mx-auto w-full max-w-[30rem]">
      <div ref={stage} role="group" aria-label="Pick an emotion to see an example" className="relative aspect-square">
        <div className="stage-glow absolute inset-[12%] rounded-full opacity-35 blur-3xl" style={{ backgroundColor: color }} aria-hidden />
        <div className="absolute inset-[9%] rounded-full border border-line" aria-hidden />
        <div className="absolute inset-[18%] rounded-full border border-dashed border-line/70" aria-hidden />
        <div className="absolute inset-[33%]">
          <Face mood={busy ? 'thinking' : prediction?.emotion ?? 'idle'} unsure={!busy && prediction !== null && trustOf(prediction) !== 'confident'} />
        </div>
        {EMOTIONS.map((emotion, i) => {
          const { label, color: own, icon: Icon } = EMOTION_VIEW[emotion]
          const angle = ((i * 60 - 120) * Math.PI) / 180
          const won = prediction?.emotion === emotion
          const score = prediction && formatScore(prediction.scores[emotion])
          return (
            <button
              key={emotion} type="button" onClick={() => onPick(emotion)}
              aria-label={`${label}${score ? `, score ${score}` : ''}. Try an example`}
              className="stage-node group absolute flex w-20 -translate-x-1/2 -translate-y-1/2 flex-col items-center rounded-xl py-1"
              style={{ left: `${50 + Math.cos(angle) * distance[emotion]}%`, top: `${50 + Math.sin(angle) * distance[emotion]}%` }}
            >
              <span
                className="grid size-12 place-items-center rounded-full border-2 bg-panel transition duration-300 group-hover:scale-112 group-active:scale-95 sm:size-14"
                style={{ borderColor: won ? own : `${own}66`, boxShadow: won ? `0 0 28px ${own}88` : undefined }}
              >
                <Icon className="size-5.5 sm:size-6" style={{ color: own }} aria-hidden />
              </span>
              <span className={`mt-1 text-xs font-medium sm:text-sm ${won ? 'text-ink' : 'text-soft'}`}>{label}</span>
              {score && <span className="text-xs text-muted tabular-nums">{score}</span>}
            </button>
          )
        })}
      </div>
      <p className="mt-3 text-center text-sm text-muted">
        {prediction ? 'Closer to the face means a higher score. Scores are not probabilities.' : 'Tap an emotion to see an example.'}
      </p>
    </div>
  )
}
