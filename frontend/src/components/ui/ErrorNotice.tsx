import { CircleAlert } from 'lucide-react'
import type { ApiError } from '../../api/client'

const TITLES: Record<ApiError['kind'], string> = {
  offline: "Can’t reach the backend",
  model_unavailable: "The model isn’t loaded",
  invalid_input: "This message can’t be analyzed",
  unexpected: 'Something went wrong',
}
const HELP: Record<ApiError['kind'], string | null> = {
  offline: 'Start it from the project folder, then try again. Your message is still here.',
  model_unavailable: 'The backend is running without its model. Check its log, then restart it.',
  invalid_input: null,
  unexpected: 'Try again. If it keeps happening, check the backend log.',
}

export function ErrorNotice({ error, help }: { error: ApiError; help?: string }) {
  return (
    <div role="alert" className="flex gap-3 rounded-2xl border border-danger/35 bg-danger/8 p-5">
      <CircleAlert className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden />
      <div>
        <p className="font-semibold">{TITLES[error.kind]}</p>
        <p className="mt-1 text-sm text-soft">{help ?? HELP[error.kind] ?? error.message}</p>
        {error.kind === 'offline' && (
          <code className="mt-3 block rounded-lg bg-canvas px-3 py-2 font-mono text-xs break-words text-soft">
            .venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
          </code>
        )}
      </div>
    </div>
  )
}
