import { ExternalLink } from 'lucide-react'
import { energyStarRecord } from '../sourceLink'

export default function SourceLinks({ href, product }: { href: string, product?: string }) {
  const record = energyStarRecord(href)
  const style = 'inline-flex items-center gap-1 text-accent hover:underline'
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2">
      <a href={href} target="_blank" rel="noreferrer" className={style}
        aria-label={product ? `View source for ${product}` : undefined}>
        {product ? 'View source' : 'Open source document'} <ExternalLink size={14} />
      </a>
      {record && (
        <a href={record} target="_blank" rel="noreferrer" className={style}
          aria-label={product ? `Full record (JSON) for ${product}` : undefined}>
          Full record (JSON) <ExternalLink size={14} />
        </a>
      )}
    </div>
  )
}
