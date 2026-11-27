import { describe, expect, it } from 'vitest'
import { betragAusEingabe, betragFuerEingabe, summeBetraege } from './geld'

describe('betragAusEingabe', () => {
  it('versteht deutsche und technische Schreibweise', () => {
    expect(betragAusEingabe('409,30')).toBe('409.30')
    expect(betragAusEingabe('1.234,5')).toBe('1234.50')
    expect(betragAusEingabe('409.30')).toBe('409.30')
    expect(betragAusEingabe(' 195,74 € ')).toBe('195.74')
    expect(betragAusEingabe('12,345')).toBeNull()
    expect(betragAusEingabe('abc')).toBeNull()
    expect(betragAusEingabe('')).toBeNull()
  })
})

describe('betragFuerEingabe und summeBetraege', () => {
  it('rechnet in Cent', () => {
    expect(betragFuerEingabe('409.3')).toBe('409,30')
    expect(summeBetraege(['179.50', '229.80'])).toBe('409.30')
    expect(summeBetraege(['0.10', '0.20'])).toBe('0.30')
  })
})
