import type { Message, Session, StreamEvent } from './types'

async function request(path: string, options?: RequestInit) {
  const response = await fetch('/api/' + path, { signal: AbortSignal.timeout(90_000), ...options })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : 'Request failed. Please try again.')
  }
  return response
}

export async function listSessions(): Promise<Session[]> {
  return (await request('sessions')).json()
}

export async function loadSession(id: string): Promise<{ id: string; messages: Message[] }> {
  return (await request('sessions/' + encodeURIComponent(id))).json()
}

export async function getModelInfo(): Promise<{ model: string; configured: boolean }> {
  return (await request('health', { cache: 'no-store' })).json()
}

export async function ask(question: string, sessionId: string | null, onStatus: (message: string) => void, apiKey: string) {
  const headers = new Headers({ 'Content-Type': 'application/json' })
  if (apiKey) headers.set('Authorization', 'Bearer ' + apiKey)
  const response = await request('ask', {
    method: 'POST',
    headers,
    redirect: 'error',
    body: JSON.stringify({ question, session_id: sessionId }),
  })

  const reader = response.body?.pipeThrough(new TextDecoderStream()).getReader()
  if (!reader) throw new Error('No response received. Please try again.')

  let pending = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      const lines = (pending + (value ?? '')).split('\n')
      pending = done ? '' : lines.pop()!
      for (const line of lines) {
        if (!line.trim()) continue
        const event: StreamEvent = JSON.parse(line)
        if (event.type === 'status') onStatus(event.message)
        if (event.type === 'error') throw new Error(event.message)
        if (event.type === 'answer') return event
      }
      if (done) throw new Error('The connection ended before the answer was ready. Please try again.')
    }
  } finally {
    reader.releaseLock()
  }
}

export function errorText(error: unknown): string {
  if (error instanceof TypeError) return 'Could not reach the server. Please check your connection.'
  if (error instanceof SyntaxError) return 'The server returned an incomplete response. Please try again.'
  if (error instanceof DOMException) return 'The response took too long. Please try again.'
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}
