import type { Organisation, OrganisationTyp } from '../api/client'

export const ORGANISATION_TYP: Record<OrganisationTyp, string> = {
  bestattungsinstitut: 'Bestattungsinstitut',
  behoerde: 'Behörde',
  betreuung: 'Betreuung',
}

/** Suchtreffer ab einem Wortanfang („pol“ findet „Polizeiinspektion Erding“, „erd“ ebenfalls,
 *  „peter paul“ findet „Bestattungen Peter Paul Lindner“). */
export function passt(name: string, suche: string): boolean {
  const s = suche.trim().toLowerCase().replace(/\s+/g, ' ')
  if (!s) return true
  const n = name.toLowerCase().replace(/\s+/g, ' ')
  return n.startsWith(s) || [...n.matchAll(/[\s-]+/g)].some((m) => n.startsWith(s, m.index + m[0].length))
}

type Kontakt = Pick<Organisation, 'strasse' | 'hausnummer' | 'plz' | 'ort' | 'email' | 'telefon'>

/** Einzeilige Kontaktangabe für Listen: Adresse · E-Mail · Telefon. */
export function kontaktText(o: Kontakt): string {
  const adresse = o.strasse ? `${o.strasse} ${o.hausnummer ?? ''}, ${o.plz ?? ''} ${o.ort ?? ''}`.replace(/\s+,/, ',') : null
  return [adresse, o.email, o.telefon].filter(Boolean).join(' · ') || '–'
}
