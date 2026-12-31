import { CircleHelp, MessageSquare, Plus, X } from 'lucide-react'
import type { Session } from '../types'

interface SidebarProps {
  sessions: Session[]
  selected: string | null
  disabled: boolean
  error: string
  onSelect: (id: string | null) => void
  onRetry: () => void
  onClose?: () => void
}

export function Brand() {
  return (
    <div className="flex items-center gap-2.5">
      <img src="/guide.svg" alt="" width="34" height="34" />
      <div className="leading-tight">
        <div className="text-[17px] font-semibold tracking-tight">ViewSonic</div>
        <div className="text-xs text-muted">Product Guide</div>
      </div>
    </div>
  )
}

export default function Sidebar({ sessions, selected, disabled, error, onSelect, onRetry, onClose }: SidebarProps) {
  return (
    <aside className="flex h-full flex-col gap-6 bg-surface px-4 py-6 text-sm">
      <div className="flex items-center justify-between px-1.5">
        <Brand />
        {onClose && <button aria-label="Close sidebar" onClick={onClose} className="p-2"><X size={18} /></button>}
      </div>
      <button
        className="flex items-center justify-center gap-2 rounded-xl border border-line bg-white py-2.5 font-medium shadow-xs hover:border-blue-300 hover:text-accent"
        disabled={disabled}
        onClick={() => onSelect(null)}
      >
        <Plus size={17} /> New chat
      </button>
      <nav aria-label="Conversation history" className="min-h-0 flex-1 overflow-y-auto">
        <h2 className="mb-2 px-2 text-xs font-semibold text-muted">Recent chats</h2>
        {error ? (
          <div role="alert" className="space-y-1 px-2 py-1 text-muted">
            <p>{error}</p>
            <button onClick={onRetry} className="text-accent hover:underline">Reload history</button>
          </div>
        ) : sessions.length === 0 && (
          <p className="px-2 py-1 text-[13px] leading-5 text-muted">Your conversations will appear here.</p>
        )}
        {sessions.map(({ id, title }) => (
          <button
            key={id}
            title={title}
            disabled={disabled}
            aria-current={id === selected ? 'page' : undefined}
            onClick={() => onSelect(id)}
            className="mb-1 flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2.5 hover:bg-black/4 aria-[current=page]:bg-blue-100/80 aria-[current=page]:text-accent"
          >
            <MessageSquare size={15} />
            <span className="truncate">{title}</span>
          </button>
        ))}
      </nav>
      <details className="mx-1.5 border-t border-line pt-4 text-muted">
        <summary className="flex items-center gap-2 text-[13px] font-medium hover:text-ink">
          <CircleHelp size={16} /> About this guide
        </summary>
        <p className="mt-3 text-[13px] leading-5">
          This assistant searches local ViewSonic documents. Check the quoted passages and official links
          before acting on an answer.
        </p>
      </details>
    </aside>
  )
}
