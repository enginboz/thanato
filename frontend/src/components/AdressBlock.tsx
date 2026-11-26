import { useQuery } from '@tanstack/react-query'
import { useState, type FocusEvent, type ReactNode } from 'react'
import { gleich, pruefAbfrage, vollstaendig, type AdressFelder } from '../lib/adressen'
import { Hinweis } from './ui'

/** Umschließt die vier Adressfelder (unsichtbar, das Raster bleibt erhalten) und prüft die
 *  Adresse, sobald der Fokus den Block verlässt. Das Ergebnis erscheint darunter. */
export function AdressBlock({
  adresse,
  onVorschlag,
  children,
  ergebnisKlasse = 'sm:col-span-6',
}: {
  adresse: AdressFelder
  onVorschlag: (vorschlag: AdressFelder) => void
  children: ReactNode
  ergebnisKlasse?: string
}) {
  const [ausgeloest, setAusgeloest] = useState<AdressFelder | null>(null)
  // Ändert jemand die Adresse nach der Prüfung, ist das alte Ergebnis nicht mehr gültig.
  const ziel = ausgeloest && gleich(ausgeloest, adresse) ? ausgeloest : null

  function verlassen(e: FocusEvent<HTMLDivElement>) {
    if (!e.currentTarget.contains(e.relatedTarget as Node | null) && vollstaendig(adresse)) {
      setAusgeloest({ ...adresse })
    }
  }

  return (
    <div className="contents" onBlur={verlassen}>
      {children}
      {/* Platz reservieren, sobald die Adresse vollständig ist: Würde die Zeile erst beim
          Verlassen des Blocks eingeblendet, rutschte alles darunter weg – ein gerade angeklickter
          Knopf bekäme den Klick nicht mehr. Beim Tippen stört das Verschieben dagegen nicht. */}
      {(ziel || vollstaendig(adresse)) && (
        <div className={`${ergebnisKlasse} -mt-2 min-h-9`}>
          {ziel && (
            <Ergebnis
              adresse={ziel}
              onVorschlag={(v) => {
                onVorschlag(v)
                setAusgeloest(v)
              }}
            />
          )}
        </div>
      )}
    </div>
  )
}

function Ergebnis({ adresse, onVorschlag }: { adresse: AdressFelder; onVorschlag: (v: AdressFelder) => void }) {
  const { data, isFetching, isError } = useQuery(pruefAbfrage(adresse))

  const zeile = (stil: string, inhalt: ReactNode) => (
    <div aria-live="polite" className={`rounded-lg px-3 py-2 text-sm ${stil}`}>
      {inhalt}
    </div>
  )

  if (isFetching && !data) return zeile('text-slate-500', 'Prüfe Adresse …')
  if (isError || !data) return null
  switch (data.status) {
    case 'gefunden':
      return zeile('text-emerald-700', '✓ Adresse gefunden')
    case 'abweichung':
      return zeile(
        'bg-amber-50 text-amber-800',
        <>
          ⚠ {data.hinweise.join(' ')}
          {data.vorschlag && (
            <button
              type="button"
              className="ml-2 font-medium underline hover:no-underline"
              onClick={() => onVorschlag(data.vorschlag!)}
            >
              Vorschlag übernehmen: {data.vorschlag.strasse} {data.vorschlag.hausnummer}, {data.vorschlag.plz}{' '}
              {data.vorschlag.ort}
            </button>
          )}
        </>,
      )
    case 'nicht_gefunden':
      return zeile('bg-amber-50 text-amber-800', '⚠ Adresse wurde nicht gefunden. Bitte prüfen – speichern ist trotzdem möglich.')
    case 'nicht_erreichbar':
      return zeile('text-slate-500', 'Adressdienst nicht erreichbar – Adresse wurde nicht geprüft.')
    default:
      return null
  }
}

export function AdressWarnung({ offen }: { offen: string[] }) {
  if (offen.length === 0) return null
  return (
    <Hinweis art="info">
      Nicht gefunden: <strong>{offen.join(', ')}</strong>. Bitte die Adresse prüfen. Ist sie richtig, noch einmal auf
      „Trotzdem speichern“ klicken.
    </Hinweis>
  )
}
