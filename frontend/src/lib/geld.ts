/** Betrag aus einer Eingabe wie „1.234,56“, „409,3“ oder „409.30“ als API-String „1234.56“;
 *  null bei ungültiger Eingabe. */
export function betragAusEingabe(text: string): string | null {
  let t = text.trim().replace(/\s|€/g, '')
  if (!t) return null
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.') // deutsche Schreibweise
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return null
  return Number(t).toFixed(2)
}

/** API-Betrag („409.30“) für ein Eingabefeld („409,30“). */
export function betragFuerEingabe(betrag: string): string {
  return Number(betrag).toFixed(2).replace('.', ',')
}

/** Summe von API-Beträgen, rechnerisch in Cent (keine Rundungsfehler). */
export function summeBetraege(betraege: string[]): string {
  const cent = betraege.reduce((s, b) => s + Math.round(Number(b) * 100), 0)
  return (cent / 100).toFixed(2)
}
