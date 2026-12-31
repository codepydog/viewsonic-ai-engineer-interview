import { useEffect, useRef, useState } from 'react'
import { LoaderCircle, PanelLeft, SquarePen } from 'lucide-react'
import { ask, errorText, listSessions, loadSession } from './api'
import ChatMessage from './components/ChatMessage'
import Composer from './components/Composer'
import ModelSettings from './components/ModelSettings'
import Sidebar, { Brand } from './components/Sidebar'
import Welcome from './components/Welcome'
import type { Message, Session } from './types'

export default function App() {
  const [sessions, setSessions] = useState<Session[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [historyError, setHistoryError] = useState('')
  const [loading, setLoading] = useState(true)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [apiKey, setApiKey] = useState('')
  const input = useRef<HTMLTextAreaElement>(null)
  const drawer = useRef<HTMLDialogElement>(null)
  const thread = useRef<HTMLDivElement>(null)
  const busy = loading || !!status

  async function refreshHistory() {
    setLoading(true)
    try {
      setSessions(await listSessions())
      setHistoryError('')
    } catch (reason) {
      setHistoryError(errorText(reason))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void refreshHistory() }, [])

  useEffect(() => {
    const pane = thread.current
    if (!pane) return
    pane.scrollTop = pane.scrollHeight
    const latest = pane.querySelector('[role="log"] > article:last-child')
    if (latest) {
      const offset = latest.getBoundingClientRect().top - pane.getBoundingClientRect().top
      if (offset < 16) pane.scrollTop += offset - 16
    }
  }, [messages, status])

  async function selectSession(id: string | null) {
    drawer.current?.close()
    if (busy) return
    setError('')
    setLoading(true)
    try {
      const history = id ? (await loadSession(id)).messages : []
      setMessages(history)
      setSessionId(id)
      setDraft('')
      if (!id) requestAnimationFrame(() => input.current?.focus())
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setLoading(false)
    }
  }

  function openSettings() {
    drawer.current?.close()
    setSettingsOpen(true)
  }

  async function submit(text: string) {
    const question = text.trim()
    if (!question || busy) return

    setError('')
    setDraft('')
    if (/^\/model(?:\s|$)/i.test(question)) {
      openSettings()
      return
    }
    setStatus('Checking documents…')
    setMessages([...messages, { role: 'user', content: question, sources: [] }])
    try {
      const result = await ask(question, sessionId, setStatus, apiKey)
      setMessages((current) => [...current, {
        role: 'assistant', content: result.content, sources: result.sources, cards: result.cards,
      }])
      setSessionId(result.session_id)
      void refreshHistory()
    } catch (reason) {
      setError(errorText(reason))
      setMessages(messages)
      setDraft(question)
    } finally {
      setStatus('')
    }
  }

  const sidebar = {
    sessions, selected: sessionId, disabled: busy, error: historyError,
    onRetry: refreshHistory, onSelect: selectSession, onSettings: openSettings,
  }

  const composer = (
    <Composer
      input={input} value={draft} disabled={busy} error={error}
      onChange={setDraft} onSubmit={submit} onDismiss={() => setError('')}
    />
  )

  return (
    <div className="flex h-dvh">
      {settingsOpen && (
        <ModelSettings
          hasKey={!!apiKey}
          onClose={() => setSettingsOpen(false)}
          onSave={(key) => {
            setApiKey(key)
            setSettingsOpen(false)
            setError('')
            input.current?.focus()
          }}
        />
      )}
      <div className="hidden w-64 shrink-0 border-r border-line md:block">
        <Sidebar {...sidebar} />
      </div>
      <dialog
        ref={drawer}
        className="m-0 h-dvh max-h-none w-72 backdrop:bg-slate-900/25"
        aria-label="Conversations"
        onClick={(event) => { if (event.target === drawer.current) drawer.current.close() }}
      >
        <Sidebar {...sidebar} onClose={() => drawer.current?.close()} />
      </dialog>
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-line px-3 py-2.5 md:hidden">
          <button className="p-2" aria-label="Open sidebar" onClick={() => drawer.current?.showModal()}>
            <PanelLeft size={21} />
          </button>
          <Brand />
          <button className="p-2" aria-label="New chat" disabled={busy} onClick={() => selectSession(null)}>
            <SquarePen size={20} />
          </button>
        </header>
        {messages.length === 0 ? (
          <div className="flex flex-1 flex-col overflow-y-auto px-5 py-8 sm:px-8">
            <div className="mx-auto my-auto w-full max-w-[680px]">
              <div className="mb-7 text-center">
                <img src="/manuals.svg" width="132" height="96" alt="" className="mx-auto mb-5" />
                <h1 className="text-[27px] leading-tight font-semibold tracking-tight sm:text-[32px]">How can I help?</h1>
                <p className="mt-2 text-[15px] leading-6 text-muted">Ask about a ViewSonic product and check the original sources.</p>
              </div>
              {composer}
              <Welcome onAsk={submit} disabled={busy} />
            </div>
          </div>
        ) : (
          <>
            <div className="flex-1 overflow-y-auto px-5 sm:px-8" ref={thread}>
              <div key={sessionId} role="log" aria-label="Conversation" className="mx-auto max-w-[700px] space-y-8 py-8 leading-7 wrap-anywhere">
                {messages.map((message, index) => <ChatMessage key={index} message={message} />)}
                {status && <div role="status" className="flex items-center gap-2 text-sm text-muted">
                  <LoaderCircle size={16} className="text-accent motion-safe:animate-spin" /> {status}
                </div>}
              </div>
            </div>
            <div className="px-5 pt-2 pb-5 sm:px-8 sm:pb-8">
              <div className="mx-auto max-w-[700px]">{composer}</div>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
