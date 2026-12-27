/**
 * Where the backend is. Empty means the same address as the website, on your own computer and on Render.
 * GitHub Pages can only host the website, so there VITE_API_URL has to name a backend hosted somewhere else.
 */
export const API_URL = (import.meta.env.VITE_API_URL ?? '').trim().replace(/\/+$/, '')

/** The backend is on a server that may be asleep, and messages leave this computer. */
export const HOSTED = API_URL !== '' || import.meta.env.MODE === 'hosted'

/** On GitHub Pages without a backend, nothing may be sent: the messages would go to GitHub's server instead. */
export const NO_BACKEND = import.meta.env.MODE === 'pages' && API_URL === ''
