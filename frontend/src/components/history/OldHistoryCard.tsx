import { useState } from 'react'
import { ApiError } from '../../api/client'
import { importHistory } from '../../api/history'
import type { Imported } from '../../api/types'
import { useFocusFallback } from '../../hooks/useFocusFallback'
import { deleteOldHistory, readOldHistory } from '../../lib/oldHistory'
import { Button } from '../ui/Button'
import { Notice } from '../ui/Notice'

function amounts(messages: number, files: number): string {
  const parts = [messages > 0 && `${messages} ${messages === 1 ? 'message' : 'messages'}`, files > 0 && `${files} ${files === 1 ? 'file' : 'files'}`]
  return parts.filter(Boolean).join(' and ')
}

/** Offers to copy results from before there were accounts. Nothing is copied or deleted without a click. */
export function OldHistoryCard({ onImported }: { onImported: () => void }) {
  const [old, setOld] = useState(readOldHistory)
  const [added, setAdded] = useState<Imported | null>(null)
  const [state, setState] = useState<'idle' | 'busy' | 'confirming'>('idle')
  const [error, setError] = useState<string | null>(null)
  useFocusFallback(`${old !== null} ${added !== null} ${state}`, () => document.getElementById('old-history') ?? document.getElementById('page-title'))
  if (!old) return null
  const all = amounts(old.messages.length, old.files.length)

  async function add() {
    if (!old || state === 'busy') return
    setState('busy')
    setError(null)
    try {
      setAdded(await importHistory(old))
      onImported()
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Something went wrong.')
    }
    setState('idle')
  }
  function remove() {
    try {
      deleteOldHistory()
      setOld(null)
    } catch {
      setError('This browser refused to delete them.')
      setState('idle')
    }
  }

  return (
    <section aria-labelledby="old-history" className="rounded-2xl border border-warm bg-warm/15 p-5 sm:px-6">
      <h2 id="old-history" tabIndex={-1} className="font-semibold outline-none">Older results in this browser</h2>
      <p role="status" className="mt-1 max-w-2xl text-sm text-soft">
        {!added ? `EMOTIS used to keep results in the browser, and ${all} ${old.messages.length + old.files.length === 1 ? 'is' : 'are'} still here. Add them only if they are yours, because someone else may have used this browser.`
          : added.messages + added.files > 0 ? `Added to your account: ${amounts(added.messages, added.files)}. The copy in this browser is still there, and others who use this browser can read it.`
            : 'Nothing was added. Your account already has these results or newer ones. The copy in this browser is still there.'}
      </p>
      {error && <div className="mt-4"><Notice title="That didn’t work"><p className="mt-1 text-sm text-soft">{error}</p></Notice></div>}
      {state === 'confirming' ? (
        <div role="group" aria-label="Delete from this browser" className="mt-4 flex flex-wrap items-center gap-3 text-sm">
          <p>Delete {all} from this browser? This can’t be undone.</p>
          <Button autoFocus onClick={() => setState('idle')}>Keep</Button>
          <Button kind="danger" onClick={remove}>Delete</Button>
        </div>
      ) : (
        <div className="mt-4 flex flex-wrap gap-3">
          {!added && <Button kind="primary" aria-disabled={state === 'busy'} onClick={() => void add()}>{state === 'busy' ? 'Adding' : 'Add to my account'}</Button>}
          <Button disabled={state === 'busy'} onClick={() => setState('confirming')}>Delete from this browser</Button>
        </div>
      )}
    </section>
  )
}
