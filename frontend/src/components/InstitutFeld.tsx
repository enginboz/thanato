import { useId, useState, type KeyboardEvent } from 'react'
import type { Organisation } from '../api/client'
import { RECHNUNGSMODUS } from '../lib/empfaenger'

function passt(name: string, suche: string): boolean {
  const s = suche.trim().toLowerCase()
  return !s || name.toLowerCase().split(/[\s-]+/).some((wort) => wort.startsWith(s))
}

type Option = { art: 'institut'; institut: Organisation } | { art: 'neu'; name: string }

/** Suchfeld für das Bestattungsinstitut (ARIA-Combobox). Gibt es das gesuchte Institut noch
 *  nicht, kann es direkt angelegt werden, ohne das Auftragsformular zu verlassen. */
export function InstitutFeld({
  institute,
  wert,
  onWahl,
  onNeu,
}: {
  institute: Organisation[]
  wert: string
  onWahl: (id: string) => void
  onNeu: (name: string) => void
}) {
  const [suche, setSuche] = useState<string | null>(null) // null = Name des gewählten Instituts zeigen
  const [offen, setOffen] = useState(false)
  const [aktiv, setAktiv] = useState(-1)
  const listeId = useId()
  const gewaehlt = institute.find((o) => o.id === wert)

  const getippt = suche?.trim() ?? ''
  const optionen: Option[] = [
    ...institute.filter((o) => passt(o.name, getippt)).slice(0, 8).map((o) => ({ art: 'institut' as const, institut: o })),
    ...(getippt && !institute.some((o) => o.name.toLowerCase() === getippt.toLowerCase())
      ? [{ art: 'neu' as const, name: getippt }]
      : []),
  ]
  const sichtbar = offen && optionen.length > 0

  function waehlen(o: Option) {
    if (o.art === 'institut') onWahl(o.institut.id)
    else onNeu(o.name)
    setSuche(null)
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
      setSuche(null)
    }
  }

  return (
    <div>
      <label htmlFor={listeId + '-feld'} className="mb-1 block text-sm font-medium text-slate-700">
        Bestattungsinstitut
      </label>
      <div className="relative">
        <input
          id={listeId + '-feld'}
          name="bestattungsinstitut"
          autoComplete="off"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={sichtbar}
          aria-controls={listeId}
          aria-activedescendant={sichtbar && aktiv >= 0 ? `${listeId}-${aktiv}` : undefined}
          placeholder="Name eingeben – oder leer lassen"
          value={suche ?? gewaehlt?.name ?? ''}
          onChange={(e) => {
            setSuche(e.target.value)
            setOffen(true)
            setAktiv(-1)
          }}
          onFocus={() => setOffen(true)}
          onBlur={() => {
            setOffen(false)
            setSuche(null)
          }}
          onKeyDown={taste}
          className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 pr-9 text-sm shadow-xs outline-none transition focus:border-akzent-600 focus:ring-2 focus:ring-akzent-50"
        />
        {gewaehlt && suche === null && (
          <button
            type="button"
            aria-label="Zuordnung entfernen"
            onClick={() => onWahl('')}
            className="absolute inset-y-0 right-0 px-3 text-slate-400 hover:text-slate-700"
          >
            ×
          </button>
        )}
        {sichtbar && (
          <ul
            id={listeId}
            role="listbox"
            aria-label="Bestattungsinstitute"
            className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 text-sm shadow-lg"
          >
            {optionen.map((o, i) => (
              <li
                key={o.art === 'institut' ? o.institut.id : 'neu'}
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
                {o.art === 'institut' ? (
                  <>
                    <span className="font-medium">{o.institut.name}</span>
                    <span className="block text-xs text-slate-500">Rechnungen: {RECHNUNGSMODUS[o.institut.rechnungsmodus]}</span>
                  </>
                ) : (
                  <span className="font-medium text-akzent-700">+ „{o.name}“ als neues Institut anlegen</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="mt-1 text-sm text-slate-500">
        {gewaehlt ? `Rechnungen: ${RECHNUNGSMODUS[gewaehlt.rechnungsmodus]}` : 'Kein Institut zugeordnet'}
      </p>
    </div>
  )
}
