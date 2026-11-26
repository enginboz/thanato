export function druckText(anzahl: number, davonGedruckt: number): string {
  const briefe = anzahl === 1 ? '1 Brief' : `${anzahl} Briefe`
  if (anzahl > 0 && davonGedruckt === anzahl) return `${briefe} erneut drucken`
  if (davonGedruckt > 0) return `${briefe} drucken (${davonGedruckt} davon erneut)`
  return `${briefe} drucken`
}
