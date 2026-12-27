import { Info } from 'lucide-react'
import { HOSTED } from '../../api/address'

/** For the aria-describedby of the message box, so that screen readers read the note with it. */
export const PRIVACY_NOTE_ID = HOSTED ? 'privacy-note' : undefined

/** Only for a backend hosted online. On your own computer, messages never leave it. `saved` is for pages that keep the message. */
export function PrivacyNote({ file = false, saved = false, className = '' }: { file?: boolean; saved?: boolean; className?: string }) {
  if (!HOSTED) return null
  return (
    <p id={PRIVACY_NOTE_ID} className={`flex gap-2 text-sm text-soft ${className}`}>
      <Info className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />
      <span>
        {file ? 'The messages in your file are' : 'Your message is'} sent to an online server to be analyzed.{' '}
        {saved ? 'Please' : `EMOTIS doesn’t save ${file ? 'them' : 'it'} there, but please`} leave out private details.
      </span>
    </p>
  )
}
