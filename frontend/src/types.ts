export interface Session {
  id: string
  title: string
  updated_at: string
}

export interface Source {
  title: string
  url: string
  passage: string
  path: string
}

export interface Message {
  role: 'user' | 'assistant'
  content: string
  sources: Source[]
}

export type StreamEvent =
  | { type: 'status' | 'error'; message: string }
  | { type: 'answer'; session_id: string; content: string; sources: Source[] }
