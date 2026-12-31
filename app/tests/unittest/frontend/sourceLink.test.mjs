import assert from 'node:assert/strict'
import test from 'node:test'
import { cardLink, sourceLink } from '../../../frontend/src/sourceLink.ts'

const url = 'https://example.org/display'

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
