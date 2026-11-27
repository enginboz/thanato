import { describe, expect, it } from 'vitest'
import type { AuszugZeile } from '../api/client'
import { alsBase64, differenz, vorausgewaehlt } from './kontoauszug'

const zeile = (betrag: string, summen: string[], treffer: AuszugZeile['treffer'] = 'sicher'): AuszugZeile => ({
  schluessel: 'x', datum: '2026-11-20', name: 'N', zweck: 'Z', betrag, saldo: null, treffer, hinweis: null,
  rechnungen: summen.map((s, i) => ({ rechnung_id: String(i), nummer: `LS-${i}`, summe: s, auftrag_id: 'a', verstorbene: 'V' })),
})

describe('kontoauszug', () => {
  it('rechnet die Differenz in Cent', () => {
    expect(differenz(zeile('409.30', ['179.50', '229.80']))).toBe('0.00')
    expect(differenz(zeile('267.26', ['260.00']))).toBe('7.26')
  })
  it('wählt nur sichere Treffer vor', () => {
    expect(vorausgewaehlt(zeile('1', ['1']))).toBe(true)
    expect(vorausgewaehlt(zeile('1', ['1'], 'vermutlich'))).toBe(false)
  })
  it('kodiert Dateien als Base64', async () => {
    expect(await alsBase64(new Blob([new Uint8Array([0xe4, 0x3b, 0x41])]))).toBe('5DtB')
  })
})
