import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useDeferredValue, useId, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { api } from '../api/client'
import type { AdressFelder } from '../lib/adressen'
import { Feld } from './ui'

type Vorschlag = AdressFelder & { bezeichnung: string | null; anzahl: number }

/** Straßenfeld mit Vorschlägen aus bereits bekannten Adressen der Praxis (ARIA-Combobox).
 *  Gefunden wird ab Wortanfang in Straße oder Institutsname sowie über die PLZ. Die gewählte
 *  Adresse wird in alle vier Felder kopiert – es entsteht kein Verweis auf andere Datensätze. */
export function StrassenFeld({
  className,
  onChange,
  onAuswahl,
  ...feld
}: {
  label: string
  name: string
  value: string
  fehler?: string
  required?: boolean
  className?: string
  onChange: (e: ChangeEvent<HTMLInputElement>) => void
  onAuswahl: (adresse: AdressFelder) => void
}) {
  const [offen, setOffen] = useState(false)
  const [aktiv, setAktiv] = useState(-1)
  const suche = useDeferredValue(feld.value.trim())
  const listeId = useId()

  const { data: vorschlaege = [] } = useQuery({
    queryKey: ['adressvorschlaege', suche],
    queryFn: async (): Promise<Vorschlag[]> => {
      const { data, error } = await api.GET('/api/adressen/vorschlaege', { params: { query: { suche } } })
      if (error) throw error
      return data
    },
    enabled: offen && suche.length > 0,
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  })
  const sichtbar = offen && suche.length > 0 && vorschlaege.length > 0

  function waehlen(v: Vorschlag) {
    onAuswahl({ strasse: v.strasse, hausnummer: v.hausnummer, plz: v.plz, ort: v.ort })
    setOffen(false)
    setAktiv(-1)
  }

  function taste(e: KeyboardEvent<HTMLInputElement>) {
    if (!sichtbar) {
      if (e.key === 'ArrowDown') setOffen(true)
      return
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setAktiv((i) => (i + 1) % vorschlaege.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setAktiv((i) => (i <= 0 ? vorschlaege.length - 1 : i - 1))
    } else if (e.key === 'Enter' && aktiv >= 0) {
      e.preventDefault() // nicht das Formular absenden
      waehlen(vorschlaege[aktiv])
    } else if (e.key === 'Escape') {
      setOffen(false)
    }
  }

  return (
    <div className={`relative ${className ?? ''}`}>
      <Feld
        {...feld}
        autoComplete="off"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={sichtbar}
        aria-controls={listeId}
        aria-activedescendant={sichtbar && aktiv >= 0 ? `${listeId}-${aktiv}` : undefined}
        onChange={(e) => {
          onChange(e)
          setOffen(true)
          setAktiv(-1)
        }}
        onKeyDown={taste}
        onBlur={() => setOffen(false)}
      />
      {sichtbar && (
        <ul
          id={listeId}
          role="listbox"
          aria-label="Bekannte Adressen"
          className="absolute z-20 mt-1 max-h-72 w-full min-w-80 overflow-auto rounded-lg border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {vorschlaege.map((v, i) => (
            <li
              key={`${v.strasse}|${v.hausnummer}|${v.plz}|${v.ort}`}
              id={`${listeId}-${i}`}
              role="option"
              aria-selected={i === aktiv}
              // mousedown statt click: sonst verliert das Feld vorher den Fokus und die Liste schließt
              onMouseDown={(e) => {
                e.preventDefault()
                waehlen(v)
              }}
              onMouseEnter={() => setAktiv(i)}
              className={`cursor-pointer px-3 py-2 ${i === aktiv ? 'bg-akzent-50' : ''}`}
            >
              <span className="font-medium">
                {v.strasse} {v.hausnummer}
              </span>
              , {v.plz} {v.ort}
              <span className="block text-xs text-slate-500">
                {[v.bezeichnung, v.anzahl > 1 ? `${v.anzahl}× verwendet` : 'einmal verwendet'].filter(Boolean).join(' · ')}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
