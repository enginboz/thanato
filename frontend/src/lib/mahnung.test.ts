import { describe, expect, it } from 'vitest'
import { mahnStand } from './mahnung'

const basis = {
  stufe: 0, naechste: 'zahlungserinnerung' as const, naechste_ab: '2026-12-10', faellig: false,
  ausgeschoepft: false, automatisch: true, pausiert: false, laufend: null, zuletzt: null,
}

describe('mahnStand', () => {
  it('beschreibt jede Lage', () => {
    expect(mahnStand(basis)).toEqual({ text: 'Erinnerung ab 10.12.2026', ton: 'neutral' })
    expect(mahnStand({ ...basis, faellig: true }).text).toBe('Zahlungserinnerung fällig')
    expect(mahnStand({ ...basis, automatisch: false }).text).toBe('Keine automatische Mahnung')
    expect(mahnStand({ ...basis, pausiert: true, automatisch: false }).text).toBe('Mahnen pausiert')
    const zuletzt = {
      versand_id: 'x', stufe: 'zahlungserinnerung' as const, weg: 'email' as const, am: '2026-12-11',
      geplant_fuer: '2026-12-11T08:00:00Z', frist: '2026-12-25',
    }
    expect(mahnStand({ ...basis, stufe: 1, naechste: 'mahnung', zuletzt }).text).toBe('Erinnert am 11.12.2026, Frist 25.12.2026')
    expect(mahnStand({ ...basis, laufend: { ...zuletzt, weg: 'post', am: null } }).text).toBe('Zahlungserinnerung in der Druckliste')
    // E-Mail: geplant für den nächsten Werktag um 9 Uhr (Berliner Zeit)
    expect(mahnStand({ ...basis, laufend: { ...zuletzt, am: null } }).text).toBe(
      'Zahlungserinnerung geplant für Fr., 11.12., 09:00 Uhr',
    )
    expect(mahnStand({ ...basis, stufe: 2, naechste: null, ausgeschoepft: true }).ton).toBe('ende')
  })
})
