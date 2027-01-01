import type { ProductCard, Source } from './types'

// ENERGY STAR product pages omit some fields, including maximum USB-C power.
export function energyStarRecord(href: string) {
  const page = 'https://www.energystar.gov/productfinder/product/certified-displays/details/'
  if (!href.startsWith(page)) return
  const id = href.slice(page.length).split('#')[0]
  if (/^\d+$/.test(id)) return `https://data.energystar.gov/resource/qbg3-d468.json?pd_id=${id}`
}

export function cardLink(card: ProductCard, sources: Source[]) {
  if (!card.url.startsWith('https://')) return
  const cited = sources.filter(s => s.path === card.path && s.url === card.url)
  if (cited.length) return sourceLink(card.url, cited.map(s => s.passage).join('\n'))
}

export function sourceLink(url: string, passage: string) {
  if (url.includes(':~:')) return url
  const encode = (text: string) => encodeURIComponent(text).replaceAll('-', '%2D')
  const fragments = passage.split('\n').flatMap((line) => {
    const text = line.trim()
    if (!text || /^[| :\-]+$/.test(text)) return []
    // A table label and its value can be separate elements on the source page.
    const cells = text.startsWith('|') ? text.split('|').map(s => s.trim()).filter(Boolean) : []
    const range = cells.length > 1 ? [cells[0], cells[cells.length - 1]] : [text]
    return ['text=' + range.map(encode).join(',')]
  })
  if (!fragments.length) return url
  return url + (url.includes('#') ? '' : '#') + ':~:' + fragments.join('&')
}
