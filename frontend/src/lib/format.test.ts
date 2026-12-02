import { datum, datumBerlin, euro, groesse } from './format'

it('formatiert Beträge und Daten deutsch', () => {
  expect(euro('1179.5')).toMatch(/1\.179,50\s€/)
  expect(euro(null)).toBe('–')
  expect(datum('2026-03-10')).toBe('10.03.2026')
})

describe('groesse', () => {
  it('wählt die passende Einheit', () => {
    expect(groesse(512)).toBe('512 B')
    expect(groesse(350 * 1024)).toBe('350 kB')
    expect(groesse(1.25 * 1024 * 1024)).toBe('1,3 MB')
  })
})

it('nimmt den Kalendertag in deutscher Zeit, nicht in UTC', () => {
  expect(datumBerlin('2026-12-01T23:30:00Z')).toBe('02.12.2026')
})
