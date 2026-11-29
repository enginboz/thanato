import type { components } from '../api/schema'

export type Aufgabe = components['schemas']['Aufgabe']
export type StartFall = components['schemas']['StartFall']

type Eintrag = {
  titel: string
  beschreibung: (schonfrist: number) => string
  /** Wohin „alle anzeigen“ führt; ohne Ziel nur die einzelnen Aufträge. */
  ziel?: { pfad: string; text: string }
}

/** Reihenfolge = Dringlichkeit: Fehler zuerst, Aufräumarbeiten zuletzt. */
export const AUFGABEN: Record<Aufgabe, Eintrag> = {
  versand_fehler: {
    titel: 'Versand prüfen',
    beschreibung: () => 'Fehlgeschlagen oder Ausgang unklar – nichts wird automatisch wiederholt.',
    ziel: { pfad: '/versand', text: 'Zum Versand' },
  },
  anfrage_fehler: {
    titel: 'Anfragen an Institute prüfen',
    beschreibung: () => 'Die automatische Anfrage konnte nicht gesendet werden.',
    ziel: { pfad: '/anfragen', text: 'Zu den Anfragen' },
  },
  mahnschreiben: {
    titel: 'Mahnschreiben freigeben',
    beschreibung: () => 'Zahlungserinnerung oder Mahnung ist fällig. Vorher kurz den Kontoeingang prüfen.',
    ziel: { pfad: '/offene-posten', text: 'Zu den offenen Posten' },
  },
  drucken: {
    titel: 'Briefe drucken',
    beschreibung: () => 'Rechnungen und Mahnschreiben in der Druckliste.',
    ziel: { pfad: '/versand', text: 'Zur Druckliste' },
  },
  freigabe: {
    titel: 'Rechnungen freigeben',
    beschreibung: () => 'Erfasst und vollständig – nach der Freigabe gehen sie zum geplanten Termin hinaus.',
    ziel: { pfad: '/versand', text: 'Zur Freigabe' },
  },
  unvollstaendig: {
    titel: 'Aufträge vervollständigen',
    beschreibung: () => 'Für die Rechnung fehlt noch etwas.',
  },
  wiedervorlage: {
    titel: 'Wiedervorlagen',
    beschreibung: () => 'Termine zum Nachfassen, die heute oder früher fällig sind.',
    ziel: { pfad: '/auftraege?filter=wiedervorlage', text: 'Alle Wiedervorlagen' },
  },
  anfragen: {
    titel: 'Anfragen senden',
    beschreibung: () => 'Beauftragung beim Institut erfragen (automatische Anfragen sind ausgeschaltet).',
    ziel: { pfad: '/anfragen', text: 'Zu den Anfragen' },
  },
  nachfassen: {
    titel: 'Nachfassen bei Instituten und Behörden',
    beschreibung: (n) => `Seit ${n} Tagen oder länger über dem Zahlungsziel. Sie werden nicht automatisch gemahnt.`,
  },
  ausgeschoepft: {
    titel: 'Mahnstufen ausgeschöpft',
    beschreibung: () => 'Erinnerung und Mahnung sind ohne Zahlung abgelaufen: nachfassen oder ausbuchen.',
    ziel: { pfad: '/offene-posten', text: 'Zu den offenen Posten' },
  },
  pause_ohne_wiedervorlage: {
    titel: 'Pausen ohne Wiedervorlage',
    beschreibung: () => 'Mahnen pausiert, aber kein Termin gesetzt – damit nichts liegen bleibt, bitte ein Datum setzen.',
  },
}

/** Wie viele Fälle je Aufgabe direkt gezeigt werden; der Rest über „alle anzeigen“. */
export const MAX_FAELLE = 5

export function sortiert<T extends { art: Aufgabe }>(aufgaben: T[]): T[] {
  const reihenfolge = Object.keys(AUFGABEN) as Aufgabe[]
  return [...aufgaben].sort((a, b) => reihenfolge.indexOf(a.art) - reihenfolge.indexOf(b.art))
}

export function anzahlText(n: number, eins: string, mehrere: string): string {
  return `${n} ${n === 1 ? eins : mehrere}`
}
