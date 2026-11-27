import { useState } from 'react'
import { Link } from 'react-router'
import type { AnfrageInstitut } from '../api/client'
import { useAnfrageSenden, useAnfragen } from '../api/hooks'
import { Button, Hinweis, Karte, Laedt, Seitenkopf } from '../components/ui'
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
        unterzeile="Bevor eine Rechnung an ein Institut geht, wird bestätigt, dass es beauftragt wurde. Anfragen gehen automatisch hinaus (eine E-Mail je Institut, Werktag 9 Uhr) – hier lassen sie sich auch vorher von Hand senden. Die Antwort erfassen Sie am Auftrag."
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

function Institut({ gruppe: g }: { gruppe: AnfrageInstitut }) {
  const senden = useAnfrageSenden()
  // Vorausgewählt: anfragbare, noch nicht angefragte Fälle
  const [auswahl, setAuswahl] = useState<Set<string>>(
    () => new Set(g.faelle.filter((f) => f.faellig && f.beauftragung === 'offen').map((f) => f.auftrag_id)),
  )
  const offen = g.faelle.filter((f) => f.beauftragung === 'offen')
  const angefragt = g.faelle.filter((f) => f.beauftragung === 'angefragt')
  const gewaehlt = g.faelle.filter((f) => auswahl.has(f.auftrag_id))

  const zeile = (f: AnfrageInstitut['faelle'][number]) => (
    <li key={f.auftrag_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 text-sm">
      <input
        type="checkbox"
        aria-label={`Auftrag ${f.nummer} auswählen`}
        checked={auswahl.has(f.auftrag_id)}
        disabled={!f.faellig || !g.email}
        onChange={(e) =>
          setAuswahl((alt) => {
            const neu = new Set(alt)
            if (e.target.checked) neu.add(f.auftrag_id)
            else neu.delete(f.auftrag_id)
            return neu
          })
        }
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
        {f.beauftragung === 'angefragt'
          ? `angefragt · Wiedervorlage ${datum(f.wiedervorlage_am)}`
          : f.geplant_fuer
            ? `geht ${mahnTermin(f.geplant_fuer)} automatisch hinaus`
            : f.faellig
              ? 'bereit'
              : `anfragbar ab ${datum(f.ab)}`}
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
      {offen.length > 0 && <ul className="divide-y divide-slate-100">{offen.map(zeile)}</ul>}
      {angefragt.length > 0 && (
        <>
          <p className="mt-4 mb-1 text-sm font-medium text-slate-700">Warten auf Antwort – bei Bedarf erneut anfragen</p>
          <ul className="divide-y divide-slate-100">{angefragt.map(zeile)}</ul>
        </>
      )}
      {senden.isError && (
        <div className="mt-3">
          <Hinweis art="fehler">{meldungAus(senden.error)}</Hinweis>
        </div>
      )}
      {senden.isSuccess && (
        <div className="mt-3">
          <Hinweis art="erfolg">{senden.data}</Hinweis>
        </div>
      )}
      <div className="mt-4 flex justify-end">
        <Button
          disabled={gewaehlt.length === 0 || !g.email || senden.isPending}
          onClick={() => senden.mutate({ institutId: g.institut_id, auftragIds: gewaehlt.map((f) => f.auftrag_id) })}
        >
          {senden.isPending
            ? 'Sende …'
            : gewaehlt.length === 1
              ? 'Anfrage zu 1 Fall senden'
              : `Anfrage zu ${gewaehlt.length} Fällen senden`}
        </Button>
      </div>
    </Karte>
  )
}
