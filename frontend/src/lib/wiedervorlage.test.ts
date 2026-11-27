import { describe, expect, it } from 'vitest'
import { anzahlFaellig, inTagen, terminText } from './wiedervorlage'

describe('inTagen', () => {
  it('rechnet über Monats- und Jahresgrenzen', () => {
    expect(inTagen('2026-11-27', 7)).toBe('2026-12-04')
    expect(inTagen('2026-12-27', 14)).toBe('2027-01-10')
    expect(inTagen('2027-02-27', 2)).toBe('2027-03-01')
  })
})

describe('terminText', () => {
  it('unterscheidet überfällig, heute und künftig', () => {
    expect(terminText('2026-02-28', '2026-11-27')).toBe('fällig seit 28.02.2026')
    expect(terminText('2026-11-27', '2026-11-27')).toBe('heute fällig')
    expect(terminText('2026-12-03', '2026-11-27')).toBe('am 03.12.2026')
  })
})

describe('anzahlFaellig', () => {
  it('zählt nur fällige', () => {
    expect(anzahlFaellig(undefined)).toBe(0)
    expect(anzahlFaellig([{ wiedervorlage_faellig: true }, { wiedervorlage_faellig: false }])).toBe(1)
  })
})
