import { ChevronDown, ExternalLink, FileText } from 'lucide-react'
import { sourceLink } from '../sourceLink'
import type { Message } from '../types'

export default function ChatMessage({ message }: { message: Message }) {
  if (message.role === 'user') {
    return (
      <div className="ml-auto w-fit max-w-[90%] rounded-2xl rounded-br-md bg-blue-50 px-4 py-3 whitespace-pre-wrap">
        {message.content}
      </div>
    )
  }

  return (
    <article>
      <h2 className="mb-2 flex items-center gap-2 text-sm font-medium">
        <img src="/guide.svg" width="24" height="24" alt="" /> Product Guide
      </h2>
      <p className="whitespace-pre-wrap">{message.content}</p>
      {message.sources.length > 0 && (
        <section aria-label="Sources" className="mt-4 space-y-2 text-sm">
          <h3 className="font-medium text-muted">Sources</h3>
          {message.sources.map(({ title, passage, url, path }, index) => (
            <details key={path + index} open={index === 0} className="group rounded-xl border border-line">
              <summary className="flex items-center gap-2 p-3 font-medium">
                <FileText size={16} className="text-accent" />
                <span>{title}</span>
                <ChevronDown size={16} className="ml-auto text-muted group-open:rotate-180" />
              </summary>
              <div className="px-4 pb-3">
                <blockquote className="max-h-64 overflow-y-auto border-l-2 border-blue-200 pl-3 leading-6 whitespace-pre-wrap text-gray-700">
                  {passage}
                </blockquote>
                {url.startsWith('https://') && (
                  <a className="mt-3 inline-flex items-center gap-1 text-accent hover:underline" href={sourceLink(url, passage)} target="_blank" rel="noreferrer">
                    Open source document <ExternalLink size={14} />
                  </a>
                )}
              </div>
            </details>
          ))}
        </section>
      )}
    </article>
  )
}
