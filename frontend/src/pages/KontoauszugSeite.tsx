import { useState } from 'react'
import { Link } from 'react-router'
import type { AuszugZeile } from '../api/client'
import { useKontoauszugPruefen, useKontoauszugUebernehmen } from '../api/hooks'
import { Button, Hinweis, Karte, Seitenkopf } from '../components/ui'
import { meldungAus } from '../lib/fehler'
import { datum, euro } from '../lib/format'
import { alsBase64, differenz, vorausgewaehlt } from '../lib/kontoauszug'

const TREFFER = {
  sicher: { text: 'Rechnungsnummer und Betrag passen', stil: 'bg-emerald-100 text-emerald-800' },
  vermutlich: { text: 'bitte prüfen', stil: 'bg-amber-100 text-amber-800' },
  keine: { text: 'nicht zugeordnet', stil: 'bg-slate-100 text-slate-600' },
  uebernommen: { text: 'schon übernommen', stil: 'bg-slate-100 text-slate-500' },
} as const

/** Kontoauszug (CSV der Bank) mit den offenen Rechnungen abgleichen. Die Datei wird nur
 *  ausgewertet, nicht gespeichert – gespeichert werden allein die übernommenen Zahlungen. */
export function KontoauszugSeite() {
  const pruefen = useKontoauszugPruefen()
  const uebernehmen = useKontoauszugUebernehmen()
  const [auswahl, setAuswahl] = useState<Set<string>>(new Set())
  const [dateiname, setDateiname] = useState('')

  const zeilen = pruefen.data ?? []
  const zuordenbar = zeilen.filter((z) => z.treffer === 'sicher' || z.treffer === 'vermutlich')
  const rest = zeilen.filter((z) => z.treffer === 'keine' || z.treffer === 'uebernommen')
  const gewaehlt = zuordenbar.filter((z) => auswahl.has(z.schluessel))
  const ergebnis = new Map((uebernehmen.data ?? []).map((e) => [e.schluessel, e]))

  async function einlesen(datei: File) {
    setDateiname(datei.name)
    uebernehmen.reset()
    const daten = await pruefen.mutateAsync(await alsBase64(datei)).catch(() => null)
    setAuswahl(new Set((daten ?? []).filter(vorausgewaehlt).map((z) => z.schluessel)))
  }

  function uebernehmenKlick() {
    uebernehmen.mutate(
      gewaehlt.map((z) => ({
        datum: z.datum,
        name: z.name,
        zweck: z.zweck,
        art: 'Gutschrift',
        betrag: z.betrag,
        saldo: z.saldo,
        rechnung_ids: z.rechnungen.map((r) => r.rechnung_id),
        abweichung_bestaetigt: Number(differenz(z)) !== 0,
      })),
    )
  }

  return (
    <div className="space-y-6">
      <Link to="/offene-posten" className="text-sm text-slate-500 hover:text-slate-900">
        ← Offene Posten
      </Link>
      <Seitenkopf
        titel="Kontoauszug abgleichen"
        unterzeile="CSV-Export der Bank hochladen. Thanato schlägt für jede Gutschrift die passenden Rechnungen vor; die Datei selbst wird nicht gespeichert."
      />

      <Karte titel="Datei">
        <label className="flex flex-wrap items-center gap-3 text-sm">
          <span className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-slate-50">
            CSV-Datei wählen
          </span>
          <input
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            aria-label="Kontoauszug (CSV)"
            onChange={(e) => {
              const datei = e.target.files?.[0]
              if (datei) void einlesen(datei)
              e.target.value = ''
            }}
          />
          <span className="text-slate-500">{pruefen.isPending ? 'Wird ausgewertet …' : dateiname || 'Noch keine Datei gewählt'}</span>
        </label>
        {pruefen.isError && (
          <div className="mt-3">
            <Hinweis art="fehler">{meldungAus(pruefen.error, 'Die Datei konnte nicht gelesen werden')}</Hinweis>
          </div>
        )}
      </Karte>

      {pruefen.isSuccess && (
        <>
          <Karte
            titel={`Zuordnungen (${zuordenbar.length})`}
            beschreibung="Sichere Treffer sind vorausgewählt. Bei „bitte prüfen“ selbst entscheiden – ein abweichender Betrag gilt mit der Auswahl als bestätigt."
          >
            {zuordenbar.length === 0 ? (
              <p className="text-sm text-slate-500">Keine Gutschriften, die zu offenen Rechnungen passen.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {zuordenbar.map((z) => (
                  <Zeile
                    key={z.schluessel}
                    zeile={z}
                    gewaehlt={auswahl.has(z.schluessel)}
                    ergebnis={ergebnis.get(z.schluessel)}
                    onWahl={(an) =>
                      setAuswahl((alt) => {
                        const neu = new Set(alt)
                        if (an) neu.add(z.schluessel)
                        else neu.delete(z.schluessel)
                        return neu
                      })
                    }
                  />
                ))}
              </ul>
            )}
            {uebernehmen.isError && (
              <div className="mt-3">
                <Hinweis art="fehler">{meldungAus(uebernehmen.error)}</Hinweis>
              </div>
            )}
            {uebernehmen.isSuccess && (
              <div className="mt-3">
                <Hinweis art="erfolg">
                  {uebernehmen.data.filter((e) => e.ok).length} Zahlung(en) übernommen
                  {uebernehmen.data.some((e) => !e.ok) && ', einige nicht – siehe Hinweise oben'}. Ist Actual eingerichtet, wird
                  automatisch gebucht.
                </Hinweis>
              </div>
            )}
            <div className="mt-4 flex justify-end">
              <Button disabled={gewaehlt.length === 0 || uebernehmen.isPending || uebernehmen.isSuccess} onClick={uebernehmenKlick}>
                {gewaehlt.length === 1 ? '1 Zahlung übernehmen' : `${gewaehlt.length} Zahlungen übernehmen`}
              </Button>
            </div>
          </Karte>

          {rest.length > 0 && (
            <Karte
              titel={`Nicht zugeordnet (${rest.length})`}
              beschreibung="Andere Einnahmen, schon bezahlte oder mehrdeutige Fälle. Leichenschau-Zahlungen darunter bitte in den offenen Posten von Hand erfassen."
            >
              <ul className="divide-y divide-slate-100 text-sm">
                {rest.map((z) => (
                  <li key={z.schluessel} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-2">
                    <span className="w-24 tabular-nums text-slate-500">{datum(z.datum)}</span>
                    <span className="min-w-0 flex-1">
                      <span className="font-medium">{z.name}</span>
                      <span className="block truncate text-slate-500" title={z.zweck}>
                        {z.zweck || '–'}
                      </span>
                      {z.hinweis && <span className="block text-xs text-slate-500">{z.hinweis}</span>}
                    </span>
                    <span className={`rounded-full px-2 py-0.5 text-xs ${TREFFER[z.treffer].stil}`}>{TREFFER[z.treffer].text}</span>
                    <span className="w-24 text-right tabular-nums">{euro(z.betrag)}</span>
                  </li>
                ))}
              </ul>
            </Karte>
          )}
        </>
      )}
    </div>
  )
}

function Zeile({
  zeile: z,
  gewaehlt,
  ergebnis,
  onWahl,
}: {
  zeile: AuszugZeile
  gewaehlt: boolean
  ergebnis?: { ok: boolean; meldung: string }
  onWahl: (an: boolean) => void
}) {
  const diff = Number(differenz(z))
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-1 py-3 text-sm">
      <input
        type="checkbox"
        aria-label={`Gutschrift vom ${datum(z.datum)} über ${euro(z.betrag)} übernehmen`}
        checked={gewaehlt}
        disabled={!!ergebnis}
        onChange={(e) => onWahl(e.target.checked)}
        className="mt-1 h-4 w-4 accent-akzent-600"
      />
      <span className="w-24 tabular-nums text-slate-500">{datum(z.datum)}</span>
      <span className="min-w-0 flex-1">
        <span className="font-medium">{z.name}</span>
        <span className="block text-slate-500">{z.zweck || '–'}</span>
        <span className="mt-1 block">
          →{' '}
          {z.rechnungen.map((r, i) => (
            <span key={r.rechnung_id}>
              {i > 0 && ' + '}
              <Link to={`/auftraege/${r.auftrag_id}`} className="font-medium text-akzent-700 hover:underline">
                {r.nummer}
              </Link>{' '}
              <span className="text-slate-500">
                ({r.verstorbene}, {euro(r.summe)})
              </span>
            </span>
          ))}
        </span>
        {z.hinweis && <span className="block text-xs text-amber-800">{z.hinweis}</span>}
        {diff !== 0 && gewaehlt && (
          <span className="block text-xs text-amber-800">
            Mit der Auswahl gilt die Abweichung von {euro(String(Math.abs(diff)))} als bestätigt; sie steht im Verlauf.
          </span>
        )}
        {ergebnis && <span className={`block text-xs ${ergebnis.ok ? 'text-emerald-700' : 'text-red-700'}`}>{ergebnis.meldung}</span>}
      </span>
      <span className={`rounded-full px-2 py-0.5 text-xs ${TREFFER[z.treffer].stil}`}>{TREFFER[z.treffer].text}</span>
      <span className="w-24 text-right font-medium tabular-nums">{euro(z.betrag)}</span>
    </li>
  )
}
