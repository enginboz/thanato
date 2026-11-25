/** Wandelt FastAPI-Validierungsfehler (422) in eine Zuordnung Feldname → Meldung um. */
export type Feldfehler = Record<string, string>

type ValidierungsDetail = { loc?: (string | number)[]; msg?: string }

export function feldfehlerAus(fehler: unknown): Feldfehler {
  const detail = (fehler as { detail?: unknown } | undefined)?.detail
  if (!Array.isArray(detail)) return {}
  const ergebnis: Feldfehler = {}
  for (const eintrag of detail as ValidierungsDetail[]) {
    const feld = eintrag.loc?.at(-1)
    if (typeof feld === 'string' && eintrag.msg && !(feld in ergebnis)) {
      ergebnis[feld] = eintrag.msg.replace(/^Value error, /, '')
    }
  }
  return ergebnis
}

export function meldungAus(fehler: unknown, standard = 'Unbekannter Fehler'): string {
  const detail = (fehler as { detail?: unknown } | undefined)?.detail
  return typeof detail === 'string' ? detail : standard
}
