import { useState } from 'react'
import { Link } from 'react-router'
import type { AnfrageInstitut } from '../api/client'
import { useAnfrageSenden, useAnfragen, useBestaetigungen } from '../api/hooks'
import { Button, Feld, Hinweis, Karte, Laedt, Seitenkopf } from '../components/ui'
import { meldungAus } from '../lib/fehler'
import { datum } from '../lib/format'
import { mahnTermin } from '../lib/mahnung'

/** Anfragen an Institute: Wurden sie wirklich beauftragt? Eine Mail je Institut mit allen Fällen. */
export function AnfragenSeite() {
  const { data, isLoading, error } = useAnfragen()
  if (isLoading) return <Laedt />
  if (!data) return <Hinweis art="fehler">{meldungAus(error, 'Anfragen konnten nicht geladen werden')}</Hinweis>
  return (
    <div className="space-y-6">
      <Seitenkopf
        titel="Anfragen an Institute"
        unterzeile="Bevor eine Rechnung an ein Institut geht, wird bestätigt, dass es beauftragt wurde. Anfragen gehen automatisch hinaus (eine E-Mail je Institut, Werktag 9 Uhr) – hier lassen sie sich auch vorher von Hand senden. Bestätigungen erfassen Sie hier gesammelt."
      />
      {data.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
          <p className="font-medium">Keine offenen Anfragen</p>
          <p className="mt-1 text-sm text-slate-500">
            Fälle erscheinen hier, wenn am Auftrag „Beauftragung beim Institut erfragen“ gesetzt ist.
          </p>
        </div>
      ) : (
        data.map((g) => <Institut key={g.institut_id} gruppe={g} />)
      )}
    </div>
  )
}

type Fall = AnfrageInstitut['faelle'][number]

function Institut({ gruppe: g }: { gruppe: AnfrageInstitut }) {
  const senden = useAnfrageSenden()
  const bestaetigen = useBestaetigungen()
  const offen = g.faelle.filter((f) => f.beauftragung === 'offen')
  const angefragt = g.faelle.filter((f) => f.beauftragung === 'angefragt')
  // Anfragen: anfragbare, noch nicht angefragte Fälle vorausgewählt
  const [auswahl, setAuswahl] = useState<Set<string>>(() => new Set(offen.filter((f) => f.faellig).map((f) => f.auftrag_id)))
  // Antwort: alle angefragten vorausgewählt – gemerkt werden nur die abgewählten, damit auch später
  // angefragte Fälle vorausgewählt sind
  const [abgewaehlt, setAbgewaehlt] = useState<Set<string>>(() => new Set())
  const [notiz, setNotiz] = useState('')
  const zuSenden = offen.filter((f) => auswahl.has(f.auftrag_id))
  const zuBestaetigen = angefragt.filter((f) => !abgewaehlt.has(f.auftrag_id))
  const fehler = senden.error ?? bestaetigen.error

  const umschalten = (set: (f: (alt: Set<string>) => Set<string>) => void, id: string, an: boolean) =>
    set((alt) => {
      const neu = new Set(alt)
      if (an) neu.add(id)
      else neu.delete(id)
      return neu
    })

  const zeile = (f: Fall, haken: { an: boolean; aktiv: boolean; onWahl: (an: boolean) => void; label: string }) => (
    <li key={f.auftrag_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 text-sm">
      <input
        type="checkbox"
        aria-label={haken.label}
        checked={haken.an}
        disabled={!haken.aktiv}
        onChange={(e) => haken.onWahl(e.target.checked)}
        className="h-4 w-4 accent-akzent-600"
      />
      <Link to={`/auftraege/${f.auftrag_id}`} className="w-14 font-medium tabular-nums hover:underline">
        {f.nummer}
      </Link>
      <span className="w-28 tabular-nums">{datum(f.datum)}</span>
      <span className="flex-1">
        {f.verstorbene} <span className="text-slate-500">· * {datum(f.geburtsdatum)}</span>
      </span>
      <span className="text-right text-xs text-slate-500">
        {f.beauftragung === 'angefragt' ? (
          <>
            angefragt · Wiedervorlage {datum(f.wiedervorlage_am)}
            {g.email && (
              <button
                className="ml-2 text-akzent-700 hover:underline"
                disabled={senden.isPending}
                onClick={() => senden.mutate({ institutId: g.institut_id, auftragIds: [f.auftrag_id] })}
              >
                erneut anfragen
              </button>
            )}
          </>
        ) : f.geplant_fuer ? (
          `geht ${mahnTermin(f.geplant_fuer)} automatisch hinaus`
        ) : f.faellig ? (
          'bereit'
        ) : (
          `anfragbar ab ${datum(f.ab)}`
        )}
        {f.fehler && <span className="block text-red-700">{f.fehler}</span>}
      </span>
    </li>
  )

  return (
    <Karte titel={g.name} beschreibung={g.email ?? undefined}>
      {!g.email && (
        <div className="mb-3">
          <Hinweis art="info">
            Für dieses Institut ist keine E-Mail-Adresse hinterlegt –{' '}
            <Link to="/organisationen" className="underline">
              bei den Instituten ergänzen
            </Link>
            .
          </Hinweis>
        </div>
      )}
      {offen.length > 0 && (
        <>
          <ul className="divide-y divide-slate-100">
            {offen.map((f) =>
              zeile(f, {
                an: auswahl.has(f.auftrag_id),
                aktiv: f.faellig && !!g.email,
                onWahl: (an) => umschalten(setAuswahl, f.auftrag_id, an),
                label: `Auftrag ${f.nummer} anfragen`,
              }),
            )}
          </ul>
          <div className="mt-3 flex justify-end">
            <Button
              disabled={zuSenden.length === 0 || !g.email || senden.isPending}
              onClick={() => senden.mutate({ institutId: g.institut_id, auftragIds: zuSenden.map((f) => f.auftrag_id) })}
            >
              {senden.isPending
                ? 'Sende …'
                : zuSenden.length === 1
                  ? 'Anfrage zu 1 Fall senden'
                  : `Anfrage zu ${zuSenden.length} Fällen senden`}
            </Button>
          </div>
        </>
      )}
      {angefragt.length > 0 && (
        <div className={offen.length > 0 ? 'mt-6 border-t border-slate-100 pt-4' : undefined}>
          <p className="text-sm font-medium text-slate-700">Warten auf Antwort</p>
          <p className="mb-1 text-sm text-slate-500">
            Antwort erhalten? Nicht bestätigte Fälle abwählen und den Rest als bestätigt erfassen. „Nicht beauftragt“ erfassen Sie
            am jeweiligen Auftrag.
          </p>
          <ul className="divide-y divide-slate-100">
            {angefragt.map((f) =>
              zeile(f, {
                an: !abgewaehlt.has(f.auftrag_id),
                aktiv: true,
                onWahl: (an) => umschalten(setAbgewaehlt, f.auftrag_id, !an),
                label: `Auftrag ${f.nummer} als bestätigt erfassen`,
              }),
            )}
          </ul>
          <div className="mt-3 flex flex-wrap items-end justify-end gap-3">
            <Feld
              label="Notiz (optional)"
              name={`bestaetigung_${g.institut_id}`}
              className="min-w-56 flex-1"
              maxLength={500}
              placeholder="z. B. Mail vom 05.12."
              value={notiz}
              onChange={(e) => setNotiz(e.target.value)}
            />
            <Button
              disabled={zuBestaetigen.length === 0 || bestaetigen.isPending}
              onClick={() =>
                bestaetigen.mutate(
                  { institutId: g.institut_id, auftragIds: zuBestaetigen.map((f) => f.auftrag_id), notiz },
                  { onSuccess: () => setNotiz('') },
                )
              }
            >
              {zuBestaetigen.length === 1 ? '1 Fall als bestätigt erfassen' : `${zuBestaetigen.length} Fälle als bestätigt erfassen`}
            </Button>
          </div>
        </div>
      )}
      {fehler && (
        <div className="mt-3">
          <Hinweis art="fehler">{meldungAus(fehler)}</Hinweis>
        </div>
      )}
      {(senden.isSuccess || bestaetigen.isSuccess) && (
        <div className="mt-3">
          <Hinweis art="erfolg">{bestaetigen.data ?? senden.data}</Hinweis>
        </div>
      )}
    </Karte>
  )
}
