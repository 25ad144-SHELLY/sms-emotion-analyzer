import type { Emotion } from '../api/types'

/** One message per emotion. A backend test checks that the model is confident about each of them, except neutral until V3 is released. */
export const HOME_EXAMPLES: Record<Emotion, string> = {
  sadness: 'I miss you and I feel so lonely tonight',
  joy: 'I am happy, today was wonderful!',
  love: 'Thinking of you, my sweet and caring darling',
  anger: "I'm so angry you forgot again!",
  fear: "I'm so nervous about my exam tomorrow",
  surprise: 'Wow, I was amazed by the surprise party',
  neutral: 'The meeting is at 3 pm in room four',
}

/** Shows what the model gets wrong, and that the app says so. */
export const TRICKY_EXAMPLE = "I'm not happy about this"
