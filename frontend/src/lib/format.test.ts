import { datum, euro } from './format'

it('formatiert Beträge und Daten deutsch', () => {
  expect(euro('1179.5')).toMatch(/1\.179,50\s€/)
  expect(euro(null)).toBe('–')
  expect(datum('2026-03-10')).toBe('10.03.2026')
})
