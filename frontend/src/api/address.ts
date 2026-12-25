/**
 * Where the backend is. Empty means the same address as the website, which is how it runs on your own computer.
 * GitHub Pages can only host the website, so there VITE_API_URL has to name a backend hosted somewhere else.
 */
export const API_URL = (import.meta.env.VITE_API_URL ?? '').trim().replace(/\/+$/, '')

/** On GitHub Pages without a backend, nothing may be sent: the messages would go to GitHub's server instead. */
export const NO_BACKEND = import.meta.env.MODE === 'pages' && API_URL === ''
