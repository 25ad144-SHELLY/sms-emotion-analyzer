import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach } from 'vitest'

// Charts are loaded when first needed, which can take over a second on a busy computer.
configure({ asyncUtilTimeout: 5000 })

// jsdom does not scroll.
Element.prototype.scrollIntoView ??= () => {}
// Like current Chrome and Edge, return a promise: returning it from an effect by mistake would crash React.
window.scrollTo = (() => Promise.resolve()) as unknown as typeof window.scrollTo

afterEach(() => {
  cleanup()
  localStorage.clear()
})
