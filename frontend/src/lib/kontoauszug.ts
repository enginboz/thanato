import type { AuszugZeile } from '../api/client'
import { summeBetraege } from './geld'

/** Differenz zwischen Gutschrift und Summe der zugeordneten Rechnungen („0.00“ = passt). */
export function differenz(z: AuszugZeile): string {
  return summeBetraege([z.betrag, `-${summeBetraege(z.rechnungen.map((r) => r.summe))}`])
}

/** Vorauswahl: sichere Treffer werden übernommen, vermutliche erst nach eigener Prüfung. */
export function vorausgewaehlt(z: AuszugZeile): boolean {
  return z.treffer === 'sicher'
}

/** Datei als Base64 (ohne „data:…“-Präfix) für die API. */
export async function alsBase64(datei: Blob): Promise<string> {
  const bytes = new Uint8Array(await datei.arrayBuffer())
  let binaer = ''
  for (let i = 0; i < bytes.length; i += 0x8000) binaer += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(binaer)
}
