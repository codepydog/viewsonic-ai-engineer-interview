import { ExternalLink, Monitor } from 'lucide-react'
import { cardLink } from '../sourceLink'
import type { ProductCard, Source } from '../types'

export default function ProductCards({ cards, sources }: { cards: ProductCard[]; sources: Source[] }) {
  return (
    <section aria-label="Recommended products"
      className="mt-4 grid grid-cols-[repeat(auto-fit,minmax(min(100%,210px),1fr))] gap-3 text-sm">
      {cards.map(card => {
        const href = cardLink(card, sources)
        if (!href) return null
        return (
          <div key={card.path} className="flex flex-col rounded-xl border border-blue-100 bg-blue-50/45 p-4">
            <h3 className="flex items-start gap-2 font-semibold">
              <Monitor size={17} className="mt-0.5 text-accent" />
              <span className="text-balance">{card.title}</span>
            </h3>
            <dl className="my-3 flex-1 divide-y divide-blue-100">
              {Object.entries(card.specs).map(([label, value]) => (
                <div key={label} className="flex flex-wrap justify-between gap-x-3 py-2">
                  <dt className="text-muted">{label}</dt>
                  <dd className="font-medium">{value}</dd>
                </div>
              ))}
            </dl>
            <a href={href} target="_blank" rel="noreferrer" aria-label={`View source for ${card.title}`}
              className="inline-flex w-fit items-center gap-1 text-accent hover:underline">
              View source <ExternalLink size={14} />
            </a>
          </div>
        )
      })}
    </section>
  )
}
