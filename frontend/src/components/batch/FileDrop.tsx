import { CircleAlert, Upload } from 'lucide-react'
import { type DragEvent, useRef, useState } from 'react'
import { MAX_ROWS } from '../../lib/csv'
import { SAMPLE_CSV } from '../../lib/sampleBatch'
import { Button } from '../ui/Button'

export function FileDrop({ error, onFile }: { error: string | null; onFile: (file: File, sample?: boolean) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)

  function drop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    const file = event.dataTransfer.files[0]
    if (file) onFile(file)
  }

  return (
    <div className="space-y-6">
      <div
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={drop}
        className={`grid min-h-72 place-items-center rounded-2xl border border-dashed p-8 text-center transition-colors ${over ? 'border-violet bg-raised' : 'border-line bg-panel/50'}`}
      >
        <div>
          <Upload className="mx-auto size-7 text-violet" aria-hidden />
          <p className="mt-4 font-medium">Drop a CSV file here</p>
          <p className="mx-auto mt-2 max-w-sm text-sm text-muted">
            One message per row, up to {MAX_ROWS.toLocaleString('en')} rows. The first row can hold column names.
          </p>
          <input
            ref={input} type="file" accept=".csv,text/csv" aria-label="CSV file" className="sr-only" tabIndex={-1}
            onChange={(e) => {
              const file = e.target.files?.[0]
              e.target.value = '' // so the same file can be chosen again after it is fixed
              if (file) onFile(file)
            }}
          />
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Button kind="primary" onClick={() => input.current?.click()}>Choose a file</Button>
            <Button onClick={() => onFile(new File([SAMPLE_CSV], 'sample.csv', { type: 'text/csv' }), true)}>Try sample messages</Button>
          </div>
        </div>
      </div>
      {error && (
        <div role="alert" className="flex gap-3 rounded-2xl border border-danger/35 bg-danger/8 p-5">
          <CircleAlert className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden />
          <div>
            <p className="font-semibold">This file can’t be used</p>
            <p className="mt-1 text-sm text-soft">{error}</p>
          </div>
        </div>
      )}
    </div>
  )
}
