import { useEffect, useRef, useState } from 'react'
import { ChevronRight, Cpu, Eye, EyeOff, X } from 'lucide-react'
import { getModelInfo } from '../api'

interface ModelSettingsProps {
  hasKey: boolean
  onClose: () => void
  onSave: (key: string) => void
}

export default function ModelSettings({ hasKey, onClose, onSave }: ModelSettingsProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [info, setInfo] = useState<Awaited<ReturnType<typeof getModelInfo>>>()
  const [failed, setFailed] = useState(false)
  const [draft, setDraft] = useState('')
  const [visible, setVisible] = useState(false)
  const key = draft.trim()
  const invalid = key !== '' && !/^[!-~]{1,512}$/.test(key)

  useEffect(() => {
    dialog.current?.showModal()
    getModelInfo().then(setInfo).catch(() => setFailed(true))
  }, [])

  const status = hasKey ? 'Using a key for this tab' : info?.configured ? 'Using the server key' : 'No key set'

  return (
    <dialog
      ref={dialog}
      aria-labelledby="model-title"
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl bg-white text-ink shadow-xl backdrop:bg-slate-900/30"
      onClose={onClose}
      onClick={(event) => { if (event.target === dialog.current) dialog.current.close() }}
    >
      <form
        autoComplete="off"
        className="p-5 text-sm sm:p-6"
        onSubmit={(event) => {
          event.preventDefault()
          if (key && !invalid) onSave(key)
        }}
      >
        <div className="mb-5 flex items-center justify-between">
          <h2 id="model-title" className="flex items-center gap-2 text-lg font-semibold">
            <span className="text-muted">Settings</span>
            <ChevronRight className="text-muted" size={16} /> Model
          </h2>
          <button type="button" onClick={onClose} aria-label="Close settings" className="-mr-1 rounded-lg p-1.5 text-muted hover:bg-surface">
            <X size={19} />
          </button>
        </div>
        <div className="mb-5 flex items-center gap-3 rounded-xl bg-surface p-3">
          <Cpu className="text-accent" size={21} />
          <div className="min-w-0">
            <p className="font-medium wrap-anywhere">{info?.model ?? (failed ? 'Model unavailable' : 'Loading model…')}</p>
            {(info || hasKey) && <p className="mt-0.5 text-xs text-muted">{status}</p>}
          </div>
        </div>
        <label htmlFor="gemini-key" className="font-medium">Gemini API key</label>
        <div className="relative mt-2">
          <input
            id="gemini-key"
            type={visible ? 'text' : 'password'}
            placeholder={hasKey ? 'Enter a replacement key' : 'Paste your API key'}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            aria-describedby="key-note"
            aria-invalid={invalid}
            className="w-full rounded-xl border border-line py-2.5 pr-11 pl-3 text-base focus:border-accent sm:text-sm"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
          <button
            type="button"
            className="absolute inset-y-0 right-0 px-3 text-muted hover:text-ink"
            aria-label={visible ? 'Hide key' : 'Show key'}
            onClick={() => setVisible(!visible)}
          >
            {visible ? <EyeOff size={17} /> : <Eye size={17} />}
          </button>
        </div>
        <p id="key-note" className="mt-2 text-[13px] leading-5 text-muted">
          This key applies only to this tab and clears on refresh.
        </p>
        {invalid && <p role="alert" className="mt-2 text-red-700">Check the key for spaces or invalid characters.</p>}
        <div className="mt-6 flex items-center gap-2 font-medium">
          {hasKey && (
            <button type="button" onClick={() => onSave('')} className="text-red-700 hover:underline">
              Clear key
            </button>
          )}
          <button type="button" onClick={onClose} className="ml-auto rounded-lg px-3 py-2 hover:bg-surface">Cancel</button>
          <button disabled={!key || invalid} className="rounded-lg bg-accent px-4 py-2 text-white enabled:hover:bg-blue-700 disabled:bg-blue-300">
            Save
          </button>
        </div>
      </form>
    </dialog>
  )
}
