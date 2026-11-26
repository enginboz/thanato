import { useMemo, useState } from 'react'

/** Wandelt FastAPI-Validierungsfehler (422) in eine Zuordnung Feldpfad → deutsche Meldung um.
 *  Der Pfad entspricht dem Feld im Request-Body, z. B. `verstorbene.nachname` oder
 *  `angehoerige.0.plz`. */
export type Feldfehler = Record<string, string>

type ValidierungsDetail = {
  loc?: (string | number)[]
  msg?: string
  type?: string
  ctx?: Record<string, unknown>
}

/** Pydantic liefert englische Standardtexte; übersetzt wird anhand des Fehlertyps. */
function meldung({ type = '', msg = '', ctx = {} }: ValidierungsDetail): string {
  if (type === 'missing' || type === 'string_too_short') return 'Pflichtfeld'
  if (type === 'string_too_long') return `Höchstens ${ctx.max_length} Zeichen`
  if (type === 'string_pattern_mismatch') {
    return ctx.pattern === '^\\d{5}$' ? 'Bitte eine 5-stellige PLZ angeben' : 'Ungültiges Format'
  }
  if (type.startsWith('date')) return 'Bitte ein gültiges Datum angeben'
  if (type.startsWith('time')) return 'Bitte eine gültige Uhrzeit angeben'
  if (type.startsWith('int') || type.startsWith('decimal')) return 'Bitte eine Zahl angeben'
  if (type === 'greater_than_equal') return `Mindestens ${ctx.ge}`
  if (type === 'less_than_equal') return `Höchstens ${ctx.le}`
  if (msg.includes('valid email address')) return 'Ungültige E-Mail-Adresse'
  return msg.replace(/^Value error, /, '')
}

export function feldfehlerAus(fehler: unknown): Feldfehler {
  const detail = (fehler as { detail?: unknown } | undefined)?.detail
  if (!Array.isArray(detail)) return {}
  const ergebnis: Feldfehler = {}
  for (const eintrag of detail as ValidierungsDetail[]) {
    const pfad = (eintrag.loc ?? []).filter((teil, i) => !(i === 0 && teil === 'body'))
    // Bei Union-Typen hängt Pydantic den Variantennamen an – der ist für Anwender irrelevant.
    const schluessel = pfad.filter((teil) => typeof teil === 'number' || !/^[A-Z]/.test(teil)).join('.')
    if (!(schluessel in ergebnis)) ergebnis[schluessel] = meldung(eintrag)
  }
  return ergebnis
}

export function meldungAus(fehler: unknown, standard = 'Unbekannter Fehler'): string {
  const detail = (fehler as { detail?: unknown } | undefined)?.detail
  return typeof detail === 'string' ? detail : standard
}

/** Feldfehler einer Mutation, die beim Bearbeiten des jeweiligen Feldes verschwinden. */
export function useFeldfehler(fehler: unknown) {
  const alle = useMemo(() => feldfehlerAus(fehler), [fehler])
  const [erledigt, setErledigt] = useState<{ quelle: unknown; felder: string[] }>({ quelle: null, felder: [] })
  const felder = erledigt.quelle === fehler ? erledigt.felder : []
  const offen = Object.fromEntries(Object.entries(alle).filter(([k]) => !felder.includes(k)))
  return {
    fehler: offen,
    /** Anzahl aller Feldfehler der letzten Antwort (auch bereits bearbeitete) */
    gesamt: Object.keys(alle).length,
    bearbeitet: (pfad: string) => {
      if (!(pfad in offen)) return
      // Funktional, damit mehrere Aufrufe im selben Ereignis (z. B. ganze Adresse übernehmen)
      // sich nicht gegenseitig überschreiben.
      setErledigt((alt) => ({
        quelle: fehler,
        felder: [...(alt.quelle === fehler ? alt.felder : []), pfad],
      }))
    },
  }
}
