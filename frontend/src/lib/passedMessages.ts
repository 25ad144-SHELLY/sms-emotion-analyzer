/**
 * Messages on their way to the Explain page. The browser can store navigation state on disk, so that only
 * carries a random key. The text stays in this tab's memory and is gone when the page reloads or closes.
 */
const messages = new Map<string, string>()

export const newKey = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 10)

export const passMessage = (key: string, text: string) => void messages.set(key, text)

export function passedMessage(state: unknown): string {
  const key = (state as { message?: unknown } | null)?.message
  return (typeof key === 'string' && messages.get(key)) || ''
}

export const forgetPassedMessages = () => messages.clear()
