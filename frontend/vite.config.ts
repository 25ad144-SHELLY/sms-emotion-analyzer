import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Requests to /api go to the FastAPI backend, so the browser only ever talks to one origin.
const proxy = { '/api': process.env.EMOTIS_API_URL ?? 'http://127.0.0.1:8000' }

// GitHub Pages serves the site from a folder named after the repository. Everywhere else it is at the root.
export default defineConfig(({ mode }) => ({
  base: mode === 'pages' ? '/sms-emotion-analyzer/' : '/',
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy,
    // Never serve files from outside frontend/, such as the datasets.
    fs: { strict: true, allow: ['.'] },
  },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy },
  test: {
    environment: 'jsdom', setupFiles: './tests/setup.ts', restoreMocks: true, unstubGlobals: true,
    // Whole pages are slow to render when every core is busy, so leave some free and allow for a slow computer.
    maxWorkers: '50%', testTimeout: 15_000,
  },
}))
