import { feldfehlerAus, meldungAus } from './fehler'

describe('feldfehlerAus', () => {
  it('ordnet FastAPI-Validierungsfehler den Feldern zu', () => {
    const antwort = {
      detail: [
        { loc: ['body', 'iban'], msg: 'Value error, Ungültige IBAN (Prüfziffer stimmt nicht)' },
        { loc: ['body', 'plz'], msg: "String should match pattern '^\\d{5}$'" },
      ],
    }
    expect(feldfehlerAus(antwort)).toEqual({
      iban: 'Ungültige IBAN (Prüfziffer stimmt nicht)',
      plz: "String should match pattern '^\\d{5}$'",
    })
  })

  it('liefert ein leeres Objekt für andere Fehlerformen', () => {
    expect(feldfehlerAus({ detail: 'Nicht angemeldet' })).toEqual({})
    expect(feldfehlerAus(undefined)).toEqual({})
  })
})

describe('meldungAus', () => {
  it('nimmt einen Text-Detail-Wert, sonst den Standard', () => {
    expect(meldungAus({ detail: 'Sitzung abgelaufen' })).toBe('Sitzung abgelaufen')
    expect(meldungAus({ detail: [] }, 'Fehler')).toBe('Fehler')
  })
})
