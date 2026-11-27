/** Vorschau der Empfängerregel im Formular. Spiegelt backend/src/thanato/domain/empfaenger.py –
 *  maßgeblich ist das Backend; hier geht es nur darum, die Wahl beim Ausfüllen anzuzeigen. */

export const RECHNUNGSMODUS = {
  direkt: 'Ja, direkt an das Institut',
  weiterleitung: 'Ja, mit Vermerk über der Anschrift (z. B. zur Weiterleitung)',
  an_angehoerige: 'Nein, Rechnung geht an die Angehörigen',
} as const

type Institut = { name: string; rechnungsmodus: 'direkt' | 'weiterleitung' | 'an_angehoerige' }
type Angehoerige = {
  vorname: string
  nachname: string
  email: string
  strasse: string
  hausnummer: string
  plz: string
  ort: string
}

export function nimmtRechnungenAn(institut: Institut | undefined): boolean {
  return !!institut && institut.rechnungsmodus !== 'an_angehoerige'
}

export function name(a: Pick<Angehoerige, 'vorname' | 'nachname'>, ersatz = 'Angehörige'): string {
  return [a.vorname, a.nachname].filter((t) => t.trim()).join(' ') || ersatz
}

/** Wen „Automatisch“ gerade ergibt – oder null, wenn noch niemand erreichbar ist. */
export function automatischerEmpfaenger(institut: Institut | undefined, angehoerige: Angehoerige[]): string | null {
  if (institut && nimmtRechnungenAn(institut)) return institut.name
  const mitEmail = angehoerige.findIndex((a) => a.email.trim())
  if (mitEmail >= 0) return name(angehoerige[mitEmail], `Angehörige ${mitEmail + 1}`)
  const mitPost = angehoerige.findIndex((a) => a.strasse.trim() && a.hausnummer.trim() && a.plz.trim() && a.ort.trim())
  if (mitPost >= 0) return name(angehoerige[mitPost], `Angehörige ${mitPost + 1}`)
  return null
}
