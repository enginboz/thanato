const euroFormat = new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' })

/** Beträge kommen als Dezimal-String ("179.50") aus der API. */
export function euro(betrag: string | null | undefined): string {
  return betrag == null ? '–' : euroFormat.format(Number(betrag))
}

export function datum(iso: string | null | undefined): string {
  if (!iso) return '–'
  const [j, m, t] = iso.slice(0, 10).split('-')
  return `${t}.${m}.${j}`
}

export function zeitpunkt(iso: string): string {
  return new Date(iso).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })
}

export function heuteIso(): string {
  const d = new Date()
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}
