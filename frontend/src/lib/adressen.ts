import { useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client'

export type AdressFelder = { strasse: string; hausnummer: string; plz: string; ort: string }

const norm = (a: AdressFelder): AdressFelder => ({
  strasse: a.strasse.trim(),
  hausnummer: a.hausnummer.trim(),
  plz: a.plz.trim(),
  ort: a.ort.trim(),
})

export function vollstaendig(a: Partial<AdressFelder>): a is AdressFelder {
  return !!(a.strasse?.trim() && a.hausnummer?.trim() && a.ort?.trim() && /^\d{5}$/.test(a.plz?.trim() ?? ''))
}

export function gleich(a: AdressFelder, b: AdressFelder): boolean {
  const x = norm(a)
  const y = norm(b)
  return x.strasse === y.strasse && x.hausnummer === y.hausnummer && x.plz === y.plz && x.ort === y.ort
}

/** Abfrage-Definition für die Adressprüfung. Ergebnisse bleiben im Cache, damit dieselbe Adresse
 *  nicht erneut beim Kartendienst angefragt wird (Nominatim erlaubt nur 1 Anfrage/s). */
export function pruefAbfrage(adresse: AdressFelder) {
  const a = norm(adresse)
  return {
    queryKey: ['adresspruefung', a.strasse, a.hausnummer, a.plz, a.ort] as const,
    queryFn: async () => {
      const { data, error } = await api.POST('/api/adressen/pruefen', { body: a })
      if (error) throw error
      return data
    },
    staleTime: Infinity,
    retry: false,
  }
}

async function nichtGefunden(client: QueryClient, adressen: { name: string; adresse: Partial<AdressFelder> }[]) {
  const ergebnisse = await Promise.all(
    adressen.map(async ({ name, adresse }) => {
      if (!vollstaendig(adresse)) return null
      try {
        const r = await client.fetchQuery(pruefAbfrage(adresse))
        return r.status === 'nicht_gefunden' ? name : null
      } catch {
        return null // Prüfung ist nur ein Hinweis – Fehler dürfen das Speichern nicht verhindern
      }
    }),
  )
  return ergebnisse.filter((n): n is string => n !== null)
}

/** Warnen statt sperren: Wurde eine Adresse nicht gefunden, muss das Speichern einmal bestätigt werden. */
export function useAdressBestaetigung() {
  const client = useQueryClient()
  const [offen, setOffen] = useState<string[]>([])

  return {
    /** Namen der Adressen, die nicht gefunden wurden und noch bestätigt werden müssen */
    offen,
    async darfSpeichern(adressen: { name: string; adresse: Partial<AdressFelder> }[]): Promise<boolean> {
      if (offen.length > 0) return true // zweiter Klick = bestätigt
      const namen = await nichtGefunden(client, adressen)
      setOffen(namen)
      return namen.length === 0
    },
    /** Nach jeder Änderung im Formular muss neu bestätigt werden */
    zuruecksetzen() {
      if (offen.length > 0) setOffen([])
    },
  }
}
