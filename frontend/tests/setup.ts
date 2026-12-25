import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// jsdom does not scroll.
Element.prototype.scrollIntoView ??= () => {}
// Like current Chrome and Edge, return a promise: returning it from an effect by mistake would crash React.
window.scrollTo = (() => Promise.resolve()) as unknown as typeof window.scrollTo

afterEach(() => {
  cleanup()
  localStorage.clear()
})
