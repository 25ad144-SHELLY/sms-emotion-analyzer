import { HOSTED } from '../../api/address'
import type { ApiError } from '../../api/client'
import { Notice } from './Notice'

const TITLES: Record<ApiError['kind'], string> = {
  offline: "Can’t reach the backend",
  no_backend: 'This online copy can’t analyze messages yet',
  model_unavailable: "The model isn’t loaded",
  accounts_unavailable: 'Accounts aren’t available right now',
  logged_out: 'You are logged out',
  refused: 'That didn’t work',
  forbidden: 'This address isn’t allowed',
  invalid_input: "This message can’t be analyzed",
  rate_limited: 'Too many requests',
  incompatible: 'The backend’s answer wasn’t understood',
  unexpected: 'Something went wrong',
}
const HELP: Record<ApiError['kind'], string | null> = {
  offline: HOSTED
    ? 'The server may be starting up. Wait a minute, then try again. Your message is still here.'
    : 'Start it from the project folder, then try again. Your message is still here.',
  no_backend: 'It has no backend, the part that runs the model. Your message was not sent anywhere.',
  model_unavailable: 'The backend is running without its model. Check its log, then restart it.',
  accounts_unavailable: 'The backend can’t reach its database. Try again in a moment.',
  logged_out: null,
  refused: null,
  forbidden: 'The backend only accepts this website at the addresses in its EMOTIS_ALLOWED_ORIGINS setting.',
  invalid_input: null,
  rate_limited: null,
  incompatible: 'The website and the backend may be different versions. Update both, then restart them.',
  unexpected: 'Try again. If it keeps happening, check the backend log.',
}

export function ErrorNotice({ error, help }: { error: ApiError; help?: string }) {
  return (
    <Notice title={TITLES[error.kind]}>
      <p className="mt-1 text-sm text-soft">{help ?? HELP[error.kind] ?? error.message}</p>
      {error.kind === 'no_backend' && (
        <p className="mt-2 text-sm text-soft">
          To try everything,{' '}
          <a href="https://github.com/25ad144-SHELLY/sms-emotion-analyzer#run-it" className="font-medium underline underline-offset-4 hover:text-ink">run EMOTIS on your own computer</a>.
        </p>
      )}
      {error.kind === 'offline' && !HOSTED && (
        <code className="mt-3 block rounded-lg bg-canvas px-3 py-2 font-mono text-xs break-words text-soft">
          .venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --env-file .env
        </code>
      )}
    </Notice>
  )
}
