import { describe, expect, it } from 'vitest'
import { AUFGABEN, anzahlText, sortiert, type Aufgabe } from './startseite'

describe('sortiert', () => {
  it('ordnet nach Dringlichkeit: Fehler zuerst, Aufräumen zuletzt', () => {
    const arten: Aufgabe[] = ['pause_ohne_wiedervorlage', 'freigabe', 'versand_fehler', 'mahnschreiben']
    expect(sortiert(arten.map((art) => ({ art }))).map((a) => a.art)).toEqual([
      'versand_fehler',
      'mahnschreiben',
      'freigabe',
      'pause_ohne_wiedervorlage',
    ])
  })
})

describe('AUFGABEN', () => {
  it('nennt die Schonfrist beim Nachfassen', () => {
    expect(AUFGABEN.nachfassen.beschreibung(14)).toContain('14 Tagen')
  })
})

describe('anzahlText', () => {
  it('unterscheidet Einzahl und Mehrzahl', () => {
    expect(anzahlText(1, 'Rechnung', 'Rechnungen')).toBe('1 Rechnung')
    expect(anzahlText(3, 'Rechnung', 'Rechnungen')).toBe('3 Rechnungen')
  })
})
