import type { Emotion } from '../../api/types'
import { EMOTION_VIEW } from '../../lib/emotions'

type Mood = Emotion | 'idle' | 'thinking'

interface Look {
  /** Every mouth has the same path commands, so that the browser can morph one into another. */
  mouth: string
  eye: [width: number, height: number]
  /** Rotation of the brows in degrees (inner ends down when positive) and how far they are raised. */
  brow: [turn: number, lift: number]
  blush?: boolean
}

const mouth = (left: number, right: number, y: number, top: number, bottom: number) =>
  `M ${left} ${y} Q 60 ${top} ${right} ${y} Q 60 ${bottom} ${left} ${y} Z`

const LOOKS: Record<Mood, Look> = {
  idle: { mouth: mouth(48, 72, 76, 84, 87), eye: [5, 7], brow: [0, 0] },
  thinking: { mouth: mouth(53, 67, 79, 79, 82), eye: [5, 5], brow: [-6, 3] },
  sadness: { mouth: mouth(47, 73, 84, 72, 75), eye: [5, 6], brow: [-18, 1] },
  joy: { mouth: mouth(42, 78, 71, 75, 101), eye: [6, 7], brow: [-4, 4], blush: true },
  love: { mouth: mouth(46, 74, 74, 82, 90), eye: [7, 3], brow: [-8, 3], blush: true },
  anger: { mouth: mouth(46, 74, 83, 74, 78), eye: [5, 5], brow: [20, -4] },
  fear: { mouth: mouth(46, 74, 81, 72, 86), eye: [7, 9], brow: [-16, 5] },
  surprise: { mouth: mouth(52, 68, 81, 65, 97), eye: [7, 9], brow: [0, 8] },
  neutral: { mouth: mouth(49, 71, 78, 78, 80), eye: [6, 6], brow: [0, 0] },
}

/** Brighter than the joy colour in charts, which has to be dark enough for thin bars on white. */
const JOY = '#f5b52e'

/** Used in the emotion's colour when the answer is only a guess: a crooked mouth and one raised brow. */
const UNSURE: Look = { mouth: 'M 49 81 Q 60 76 72 77 Q 60 78 49 81 Z', eye: [5, 6], brow: [0, 0] }

/** A character that takes on the emotion found. Decorative: the result is always written out as well. */
export function Face({ mood, unsure = false }: { mood: Mood; unsure?: boolean }) {
  const look = unsure ? UNSURE : LOOKS[mood]
  const color = mood === 'idle' || mood === 'thinking' ? 'var(--color-warm)' : mood === 'joy' ? JOY : EMOTION_VIEW[mood].color
  const [turn, lift] = look.brow
  return (
    <svg viewBox="0 0 120 120" className={`face size-full ${mood === 'thinking' ? 'face-thinking' : ''}`} data-mood={mood} data-unsure={unsure} aria-hidden>
      <defs>
        <radialGradient id="face-shine" cx="34%" cy="26%" r="80%">
          <stop offset="0" stopColor="#fff" stopOpacity="0.5" />
          <stop offset="0.45" stopColor="#fff" stopOpacity="0.08" />
          <stop offset="1" stopColor="#000" stopOpacity="0.16" />
        </radialGradient>
      </defs>
      <circle cx="60" cy="60" r="56" style={{ fill: color }} />
      <circle cx="60" cy="60" r="56" fill="url(#face-shine)" />
      <g className="face-look">
        <g fill="#fff" style={{ opacity: look.blush ? 0.3 : 0 }}>
          <ellipse cx="30" cy="70" rx="7" ry="4.5" /><ellipse cx="90" cy="70" rx="7" ry="4.5" />
        </g>
        <g stroke="#0b1713" strokeWidth="3.5" strokeLinecap="round">
          <line x1="36" y1="40" x2="50" y2="40" style={{ transform: `translateY(${-lift}px) rotate(${turn}deg)`, transformOrigin: '43px 40px' }} />
          <line x1="70" y1="40" x2="84" y2="40" style={{ transform: `translateY(${unsure ? -8 : -lift}px) rotate(${unsure ? 10 : -turn}deg)`, transformOrigin: '77px 40px' }} />
        </g>
        <g fill="#0b1713" className="face-blink">
          {[43, 77].map((x) => <ellipse key={x} cx={x} cy="55" style={{ rx: look.eye[0], ry: look.eye[1] }} />)}
        </g>
        <path d={look.mouth} style={{ d: `path("${look.mouth}")` }} fill="#0b1713" stroke="#0b1713" strokeWidth="3" strokeLinejoin="round" />
      </g>
    </svg>
  )
}
