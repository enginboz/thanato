import { feldfehlerAus, meldungAus } from './fehler'

describe('feldfehlerAus', () => {
  it('ordnet Validierungsfehler den Feldpfaden zu und übersetzt sie', () => {
    const antwort = {
      detail: [
        { loc: ['body', 'iban'], type: 'value_error', msg: 'Value error, Ungültige IBAN (Prüfziffer stimmt nicht)' },
        { loc: ['body', 'verstorbene', 'nachname'], type: 'string_too_short', msg: 'String should have at least 1 character' },
        { loc: ['body', 'einsatzort', 'plz'], type: 'string_pattern_mismatch', msg: '…', ctx: { pattern: '^\\d{5}$' } },
        { loc: ['body', 'verstorbene', 'geburtsdatum'], type: 'date_from_datetime_parsing', msg: '…' },
        { loc: ['body', 'angehoerige', 0], type: 'value_error', msg: 'Value error, Adresse bitte vollständig angeben' },
        { loc: ['body', 'email'], type: 'value_error', msg: 'value is not a valid email address: …' },
      ],
    }
    expect(feldfehlerAus(antwort)).toEqual({
      iban: 'Ungültige IBAN (Prüfziffer stimmt nicht)',
      'verstorbene.nachname': 'Pflichtfeld',
      'einsatzort.plz': 'Bitte eine 5-stellige PLZ angeben',
      'verstorbene.geburtsdatum': 'Bitte ein gültiges Datum angeben',
      'angehoerige.0': 'Adresse bitte vollständig angeben',
      email: 'Ungültige E-Mail-Adresse',
    })
  })

  it('lässt Namen von Union-Varianten weg', () => {
    const antwort = { detail: [{ loc: ['body', 'empfaenger', 'EmpfaengerAngehoeriger', 'index'], msg: 'x' }] }
    expect(feldfehlerAus(antwort)).toEqual({ 'empfaenger.index': 'x' })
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
