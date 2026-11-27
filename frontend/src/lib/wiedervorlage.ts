import { datum } from './format'

/** ISO-Datum `tage` Tage nach `iso` (ohne Zeitzonen-Verschiebung). */
export function inTagen(iso: string, tage: number): string {
  const [j, m, t] = iso.split('-').map(Number)
  const d = new Date(Date.UTC(j, m - 1, t + tage))
  return d.toISOString().slice(0, 10)
}

/** Schnellauswahl für den nächsten Termin. */
export const SCHNELLWAHL: { text: string; tage: number }[] = [
  { text: '1 Woche', tage: 7 },
  { text: '2 Wochen', tage: 14 },
  { text: '1 Monat', tage: 30 },
  { text: '3 Monate', tage: 91 },
]

/** Kurztext für Liste und Detailseite, z. B. „fällig seit 28.02.2026“ oder „am 03.12.2026“. */
export function terminText(am: string, heute: string): string {
  if (am === heute) return 'heute fällig'
  return am < heute ? `fällig seit ${datum(am)}` : `am ${datum(am)}`
}

export function anzahlFaellig(zeilen: { wiedervorlage_faellig: boolean }[] | undefined): number {
  return zeilen?.filter((z) => z.wiedervorlage_faellig).length ?? 0
}
