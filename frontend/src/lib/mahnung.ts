import type { MahnungStand } from '../api/client'
import { datum } from './format'

const STUFE = { zahlungserinnerung: 'Zahlungserinnerung', mahnung: 'Mahnung' } as const

export type Ton = 'neutral' | 'faellig' | 'laeuft' | 'ende'

/** Textfarbe je Ton – gleich in offenen Posten und Auftragsseite. */
export const TON_STIL: Record<Ton, string> = {
  neutral: 'text-slate-600',
  faellig: 'font-medium text-amber-800',
  laeuft: 'text-sky-800',
  ende: 'font-medium text-rose-800',
}

/** „Di., 01.12., 09:00 Uhr“ – geplanter Versand eines Mahnschreibens per E-Mail. */
export function mahnTermin(iso: string): string {
  const t = new Date(iso)
  const tag = t.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', timeZone: 'Europe/Berlin' })
  const uhr = t.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Berlin' })
  return `${tag}, ${uhr} Uhr`
}

/** Kurzbeschreibung des Mahnstands für die offenen Posten. */
export function mahnStand(m: MahnungStand): { text: string; ton: Ton } {
  if (m.laufend) {
    const wo = m.laufend.weg === 'post' ? 'in der Druckliste' : `geplant für ${mahnTermin(m.laufend.geplant_fuer)}`
    return { text: `${STUFE[m.laufend.stufe]} ${wo}`, ton: 'laeuft' }
  }
  if (m.pausiert) return { text: 'Mahnen pausiert', ton: 'neutral' }
  if (!m.automatisch) {
    return { text: m.stufe === 0 ? 'Keine automatische Mahnung' : 'Keine weitere automatische Mahnung', ton: 'neutral' }
  }
  if (m.ausgeschoepft) return { text: 'Mahnstufen ausgeschöpft', ton: 'ende' }
  if (m.faellig && m.naechste) return { text: `${STUFE[m.naechste]} fällig`, ton: 'faellig' }
  if (m.zuletzt) {
    const was = m.zuletzt.stufe === 'zahlungserinnerung' ? 'Erinnert' : 'Gemahnt'
    return { text: `${was} am ${datum(m.zuletzt.am)}, Frist ${datum(m.zuletzt.frist)}`, ton: 'neutral' }
  }
  return { text: m.naechste_ab ? `Erinnerung ab ${datum(m.naechste_ab)}` : '–', ton: 'neutral' }
}

export function stufeText(stufe: number | null | undefined): string | null {
  if (stufe === 1) return 'Zahlungserinnerung'
  if (stufe === 2) return 'Mahnung'
  return null
}
