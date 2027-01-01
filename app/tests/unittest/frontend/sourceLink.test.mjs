import assert from 'node:assert/strict'
import test from 'node:test'
import { cardLink, energyStarRecord, sourceLink } from '../../../frontend/src/sourceLink.ts'

const url = 'https://example.org/display'

test('only ENERGY STAR display pages with numeric IDs get a full record link', () => {
  const page = 'https://www.energystar.gov/productfinder/product/certified-displays/details/'
  const href = sourceLink(page + '4511323', '| Maximum Power Delivery (W) | 90 |')
  assert.equal(energyStarRecord(href), 'https://data.energystar.gov/resource/qbg3-d468.json?pd_id=4511323')
  assert.equal(energyStarRecord(page + '123?pd_id=999'), undefined)
  assert.equal(energyStarRecord(url + '/4511323'), undefined)
})

test('a product card links only to matching HTTPS citations and combines their highlights', () => {
  const card = { path: 'display.md', url }
  const sources = [
    { ...card, passage: 'Resolution' },
    { ...card, path: 'other.md', passage: 'Different model' },
    { ...card, passage: 'Power' },
  ]
  assert.equal(cardLink(card, sources), url + '#:~:text=Resolution&text=Power')
  assert.equal(cardLink({ ...card, url: url + '/other' }, sources), undefined)
  const unsafe = { ...card, url: 'javascript:alert(1)' }
  assert.equal(cardLink(unsafe, [{ ...unsafe, passage: 'Power' }]), undefined)
})

test('targets each table row and escapes fragment separators', () => {
  const passage = '| USB-C | 90 W |\n| Contrast | 1,000 & above |'
  assert.equal(sourceLink(url, passage),
    url + '#:~:text=USB%2DC,90%20W&text=Contrast,1%2C000%20%26%20above')
})

test('preserves the section as a fallback and never duplicates a directive', () => {
  const target = sourceLink(url + '#setup', 'Select HDMI.')
  assert.equal(target, url + '#setup:~:text=Select%20HDMI.')
  assert.equal(sourceLink(target, 'Other text'), target)
  assert.equal(sourceLink(url, ' | --- | --- | '), url)
})
