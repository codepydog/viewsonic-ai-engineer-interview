export interface Session {
  id: string
  title: string
}

export interface Source {
  title: string
  url: string
  passage: string
  path: string
}

export interface ProductCard {
  title: string
  path: string
  url: string
  specs: Record<string, string>
}

interface Answer {
  content: string
  sources: Source[]
  cards?: ProductCard[]
}

export interface Message extends Answer {
  role: 'user' | 'assistant'
}

export type StreamEvent =
  | { type: 'status' | 'error'; message: string }
  | ({ type: 'answer'; session_id: string } & Answer)
