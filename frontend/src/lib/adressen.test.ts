import { gleich, vollstaendig } from './adressen'

const A = { strasse: 'Lindenstraße', hausnummer: '12', plz: '80333', ort: 'München' }

it('erkennt vollständige Adressen', () => {
  expect(vollstaendig(A)).toBe(true)
  expect(vollstaendig({ ...A, plz: '8033' })).toBe(false)
  expect(vollstaendig({ ...A, hausnummer: ' ' })).toBe(false)
})

it('vergleicht ohne Leerraum am Rand', () => {
  expect(gleich(A, { ...A, strasse: ' Lindenstraße ' })).toBe(true)
  expect(gleich(A, { ...A, plz: '80335' })).toBe(false)
})
