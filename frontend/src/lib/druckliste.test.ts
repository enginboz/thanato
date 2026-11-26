import { describe, expect, it } from 'vitest'
import { druckText } from './druckliste'

describe('druckText', () => {
  it('unterscheidet ersten und erneuten Druck', () => {
    expect(druckText(1, 0)).toBe('1 Brief drucken')
    expect(druckText(1, 1)).toBe('1 Brief erneut drucken')
    expect(druckText(3, 1)).toBe('3 Briefe drucken (1 davon erneut)')
    expect(druckText(0, 0)).toBe('0 Briefe drucken')
  })
})
