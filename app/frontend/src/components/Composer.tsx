import { ArrowUp, CircleAlert, X } from 'lucide-react'
import type { Ref } from 'react'

interface ComposerProps {
  input: Ref<HTMLTextAreaElement>
  value: string
  disabled: boolean
  error: string
  onChange: (value: string) => void
  onSubmit: (value: string) => void
  onDismiss: () => void
}

export default function Composer({ input, value, disabled, error, onChange, onSubmit, onDismiss }: ComposerProps) {
  return (
    <div>
      {error && (
        <div role="alert" className="mb-3 flex items-start gap-2 rounded-xl bg-red-50 p-3 text-sm text-red-800">
          <CircleAlert size={17} className="mt-0.5" />
          <p className="flex-1">{error}</p>
          <button onClick={onDismiss} aria-label="Dismiss error"><X size={18} /></button>
        </div>
      )}
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault()
          onSubmit(value)
        }}
      >
        <textarea
          ref={input}
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Ask a product question…"
          aria-label="Product question"
          maxLength={2000}
          rows={2}
          className="field-sizing-content max-h-40 min-h-12 w-full resize-none focus-visible:outline-none"
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }
          }}
        />
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-muted">
            {value.length > 1800 ? `${value.length} / 2000` : 'Describe your needs or include a model number.'}
          </span>
          <button
            className="rounded-full bg-accent p-2 text-white enabled:hover:bg-blue-700 disabled:bg-blue-300"
            disabled={disabled || !value.trim()}
            aria-label="Send question"
            title="Send question"
          >
            <ArrowUp size={21} strokeWidth={2.2} />
          </button>
        </div>
      </form>
    </div>
  )
}
