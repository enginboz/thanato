import { automatischerEmpfaenger } from './empfaenger'

const leer = { vorname: '', nachname: '', email: '', strasse: '', hausnummer: '', plz: '', ort: '' }
const post = { ...leer, nachname: 'Post', strasse: 'Weg', hausnummer: '1', plz: '80331', ort: 'München' }
const mail1 = { ...leer, vorname: 'Anna', nachname: 'Eins', email: 'a@example.org' }
const mail2 = { ...leer, nachname: 'Zwei', email: 'z@example.org' }

describe('automatischerEmpfaenger (wie backend/domain/empfaenger.py)', () => {
  it('Institut zuerst, wenn es Rechnungen annimmt', () => {
    expect(automatischerEmpfaenger({ name: 'Institut', rechnungsmodus: 'direkt' }, [mail1])).toBe('Institut')
    expect(automatischerEmpfaenger({ name: 'Institut', rechnungsmodus: 'weiterleitung' }, [mail1])).toBe('Institut')
  })
  it('sonst Angehörige mit E-Mail vor Post, jeweils die erste', () => {
    expect(automatischerEmpfaenger({ name: 'I', rechnungsmodus: 'an_angehoerige' }, [post, mail2, mail1])).toBe('Zwei')
    expect(automatischerEmpfaenger(undefined, [leer, post])).toBe('Post')
  })
  it('niemand erreichbar', () => {
    expect(automatischerEmpfaenger(undefined, [leer])).toBeNull()
  })
})
