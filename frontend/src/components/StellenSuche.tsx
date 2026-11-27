import { useId, useState, type KeyboardEvent } from 'react'
import type { Organisation } from '../api/client'
import { ORGANISATION_TYP, kontaktText, passt } from '../lib/organisation'

type Option = { art: 'stelle'; stelle: Organisation } | { art: 'neu'; name: string }

/** Suchfeld zum Hinzufügen beteiligter Stellen (Behörden, Betreuungen) als ARIA-Combobox. Gibt
 *  es die Stelle noch nicht, lässt sie sich direkt anlegen – etwa eine neue Betreuerin. */
export function StellenSuche({
  stellen,
  onWahl,
  onNeu,
}: {
  /** Wählbare Stellen (ohne die bereits beteiligten) */
  stellen: Organisation[]
  onWahl: (stelle: Organisation) => void
  onNeu: (name: string) => void
}) {
  const [suche, setSuche] = useState('')
  const [offen, setOffen] = useState(false)
  const [aktiv, setAktiv] = useState(-1)
  const listeId = useId()

  const getippt = suche.trim()
  const optionen: Option[] = [
    ...stellen
      .filter((o) => passt(o.name, getippt))
      .slice(0, 8)
      .map((o) => ({ art: 'stelle' as const, stelle: o })),
    ...(getippt && !stellen.some((o) => o.name.toLowerCase() === getippt.toLowerCase())
      ? [{ art: 'neu' as const, name: getippt }]
      : []),
  ]
  const sichtbar = offen && optionen.length > 0

  function waehlen(o: Option) {
    if (o.art === 'stelle') onWahl(o.stelle)
    else onNeu(o.name)
    setSuche('')
    setOffen(false)
    setAktiv(-1)
  }

  function taste(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setOffen(true)
      setAktiv((i) => (i + 1) % Math.max(optionen.length, 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setAktiv((i) => (i <= 0 ? optionen.length - 1 : i - 1))
    } else if (e.key === 'Enter' && sichtbar && aktiv >= 0) {
      e.preventDefault()
      waehlen(optionen[aktiv])
    } else if (e.key === 'Escape') {
      setOffen(false)
    }
  }

  return (
    <div className="relative">
      <label htmlFor={listeId + '-feld'} className="sr-only">
        Beteiligte Stelle hinzufügen
      </label>
      <input
        id={listeId + '-feld'}
        name="beteiligte_suche"
        autoComplete="off"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={sichtbar}
        aria-controls={listeId}
        aria-activedescendant={sichtbar && aktiv >= 0 ? `${listeId}-${aktiv}` : undefined}
        placeholder="Behörde oder Betreuung suchen bzw. neu anlegen"
        value={suche}
        onChange={(e) => {
          setSuche(e.target.value)
          setOffen(true)
          setAktiv(-1)
        }}
        onFocus={() => setOffen(true)}
        onBlur={() => setOffen(false)}
        onKeyDown={taste}
        className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-xs outline-none transition focus:border-akzent-600 focus:ring-2 focus:ring-akzent-50"
      />
      {sichtbar && (
        <ul
          id={listeId}
          role="listbox"
          aria-label="Behörden und Betreuungen"
          className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {optionen.map((o, i) => (
            <li
              key={o.art === 'stelle' ? o.stelle.id : 'neu'}
              id={`${listeId}-${i}`}
              role="option"
              aria-selected={i === aktiv}
              onMouseDown={(e) => {
                e.preventDefault()
                waehlen(o)
              }}
              onMouseEnter={() => setAktiv(i)}
              className={`cursor-pointer px-3 py-2 ${i === aktiv ? 'bg-akzent-50' : ''}`}
            >
              {o.art === 'stelle' ? (
                <>
                  <span className="font-medium">{o.stelle.name}</span>
                  <span className="block text-xs text-slate-500">
                    {ORGANISATION_TYP[o.stelle.typ]} · {kontaktText(o.stelle)}
                  </span>
                </>
              ) : (
                <span className="font-medium text-akzent-700">+ „{o.name}“ neu anlegen</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
