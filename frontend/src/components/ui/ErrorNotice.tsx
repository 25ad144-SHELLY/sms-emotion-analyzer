import type { ApiError } from '../../api/client'
import { Notice } from './Notice'

const TITLES: Record<ApiError['kind'], string> = {
  offline: "Can’t reach the backend",
  model_unavailable: "The model isn’t loaded",
  invalid_input: "This message can’t be analyzed",
  incompatible: 'The backend’s answer wasn’t understood',
  unexpected: 'Something went wrong',
}
const HELP: Record<ApiError['kind'], string | null> = {
  offline: 'Start it from the project folder, then try again. Your message is still here.',
  model_unavailable: 'The backend is running without its model. Check its log, then restart it.',
  invalid_input: null,
  incompatible: 'The website and the backend may be different versions. Update both, then restart them.',
  unexpected: 'Try again. If it keeps happening, check the backend log.',
}

export function ErrorNotice({ error, help }: { error: ApiError; help?: string }) {
  return (
    <Notice title={TITLES[error.kind]}>
      <p className="mt-1 text-sm text-soft">{help ?? HELP[error.kind] ?? error.message}</p>
      {error.kind === 'offline' && (
        <code className="mt-3 block rounded-lg bg-canvas px-3 py-2 font-mono text-xs break-words text-soft">
          .venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
        </code>
      )}
    </Notice>
  )
}
