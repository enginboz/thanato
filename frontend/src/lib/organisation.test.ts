import { describe, expect, it } from 'vitest'
import { kontaktText, passt } from './organisation'

describe('passt', () => {
  it('findet ab Wortanfang', () => {
    expect(passt('Polizeiinspektion Erding', 'erd')).toBe(true)
    expect(passt('Kriminalpolizeiinspektion Erding', 'pol')).toBe(false)
    expect(passt('Bad-Wiessee', 'wie')).toBe(true)
    expect(passt('Egal', '  ')).toBe(true)
    expect(passt('Bestattungen Peter Paul Lindner', 'peter paul')).toBe(true)
    expect(passt('Lindner Test', 'Lindner Test')).toBe(true)
    expect(passt('Lindner Test', 'ind')).toBe(false)
  })
})

describe('kontaktText', () => {
  const leer = { strasse: null, hausnummer: null, plz: null, ort: null, email: null, telefon: null }
  it('fügt vorhandene Angaben zusammen', () => {
    expect(kontaktText(leer)).toBe('–')
    expect(kontaktText({ ...leer, email: 'a@b.example', telefon: '089 1' })).toBe('a@b.example · 089 1')
    expect(kontaktText({ ...leer, strasse: 'Weg', hausnummer: '1', plz: '80331', ort: 'München' })).toBe('Weg 1, 80331 München')
  })
})
