import { useState } from 'react'
import { Link } from 'react-router'
import type { Posten } from '../api/client'
import { useOffenePosten, useRechnungBezahlt } from '../api/hooks'
import { Button, Feld, Hinweis, Laedt, Seitenkopf } from '../components/ui'
import { meldungAus } from '../lib/fehler'
import { datum, euro, heuteIso } from '../lib/format'

export function OffenePostenSeite() {
  const { data, isLoading, error } = useOffenePosten()
  const [nurUeberfaellig, setNurUeberfaellig] = useState(false)
  if (isLoading) return <Laedt />
  if (!data) return <Hinweis art="fehler">{meldungAus(error, 'Offene Posten konnten nicht geladen werden')}</Hinweis>
  const posten = nurUeberfaellig ? data.posten.filter((p) => p.tage_ueberfaellig > 0) : data.posten

  return (
    <div className="space-y-6">
      <Seitenkopf
        titel="Offene Posten"
        unterzeile="Versendete Rechnungen, die noch nicht bezahlt sind. Überfällig ab 30 Tagen nach Zugang (Post: +3 Tage Laufzeit)."
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <Kennzahl titel="Offen" anzahl={data.anzahl} summe={data.summe} />
        <Kennzahl titel="Davon überfällig" anzahl={data.anzahl_ueberfaellig} summe={data.summe_ueberfaellig} warnung={data.anzahl_ueberfaellig > 0} />
      </div>

      {data.anzahl === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
          <p className="font-medium">Keine offenen Rechnungen</p>
          <p className="mt-1 text-sm text-slate-500">Alle versendeten Rechnungen sind bezahlt.</p>
        </div>
      ) : (
        <>
          <div className="flex rounded-lg border border-slate-200 bg-white p-0.5 text-sm w-fit" role="tablist">
            {[
              { wert: false, text: `Alle (${data.anzahl})` },
              { wert: true, text: `Überfällig (${data.anzahl_ueberfaellig})` },
            ].map((f) => (
              <button
                key={f.text}
                role="tab"
                aria-selected={nurUeberfaellig === f.wert}
                onClick={() => setNurUeberfaellig(f.wert)}
                className={`rounded-md px-3 py-1.5 ${nurUeberfaellig === f.wert ? 'bg-slate-100 font-medium' : 'text-slate-600 hover:text-slate-900'}`}
              >
                {f.text}
              </button>
            ))}
          </div>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-left text-slate-600">
                <tr>
                  <th className="px-4 py-3 font-medium">Rechnung</th>
                  <th className="px-4 py-3 font-medium">An</th>
                  <th className="px-4 py-3 font-medium">Versendet</th>
                  <th className="px-4 py-3 font-medium">Stand</th>
                  <th className="px-4 py-3 text-right font-medium">Betrag</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {posten.map((p) => (
                  <Zeile key={p.rechnung_id} posten={p} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

function Kennzahl({ titel, anzahl, summe, warnung = false }: { titel: string; anzahl: number; summe: string; warnung?: boolean }) {
  return (
    <div className={`rounded-xl border bg-white p-5 shadow-xs ${warnung ? 'border-red-200' : 'border-slate-200'}`}>
      <p className="text-sm text-slate-500">{titel}</p>
      <p className={`mt-1 text-2xl font-semibold tabular-nums ${warnung ? 'text-red-700' : ''}`}>{euro(summe)}</p>
      <p className="text-sm text-slate-500">{anzahl === 1 ? '1 Rechnung' : `${anzahl} Rechnungen`}</p>
    </div>
  )
}

function Zeile({ posten: p }: { posten: Posten }) {
  const [erfassen, setErfassen] = useState(false)
  const [am, setAm] = useState(heuteIso())
  const bezahlt = useRechnungBezahlt()
  return (
    <tr className={p.tage_ueberfaellig > 0 ? 'bg-red-50/40' : undefined}>
      <td className="px-4 py-3">
        <a href={`/api/rechnungen/${p.rechnung_id}/pdf`} target="_blank" rel="noreferrer" className="font-medium hover:underline">
          {p.rechnungsnummer}
        </a>
        <Link to={`/auftraege/${p.auftrag_id}`} className="block text-xs text-slate-500 hover:underline">
          {p.verstorbene}
        </Link>
      </td>
      <td className="px-4 py-3">
        {p.empfaenger}
        {p.empfaenger_email && <span className="block text-xs text-slate-500">{p.empfaenger_email}</span>}
      </td>
      <td className="px-4 py-3 whitespace-nowrap">
        {datum(p.versendet_am)}
        <span className="block text-xs text-slate-500">
          {p.weg === 'email' ? 'E-Mail' : 'Post'} ·{' '}
          {p.tage_seit_versand === 0 ? 'heute' : `vor ${p.tage_seit_versand} ${p.tage_seit_versand === 1 ? 'Tag' : 'Tagen'}`}
        </span>
      </td>
      <td className="px-4 py-3 whitespace-nowrap">
        {p.tage_ueberfaellig > 0 ? (
          <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
            {p.tage_ueberfaellig} {p.tage_ueberfaellig === 1 ? 'Tag' : 'Tage'} überfällig
          </span>
        ) : (
          <span className="text-slate-600">fällig bis {datum(p.faellig_am)}</span>
        )}
      </td>
      <td className="px-4 py-3 text-right tabular-nums">{euro(p.summe)}</td>
      <td className="px-4 py-3 text-right">
        {erfassen ? (
          <div className="flex items-end justify-end gap-2">
            <Feld label="Eingang am" type="date" name={`bezahlt_${p.rechnung_id}`} value={am} onChange={(e) => setAm(e.target.value)} />
            <Button className="px-3 py-2" disabled={bezahlt.isPending} onClick={() => bezahlt.mutate({ auftragId: p.auftrag_id, rechnungId: p.rechnung_id, am })}>
              OK
            </Button>
            <Button variante="leise" className="px-2 py-2" onClick={() => setErfassen(false)}>
              ×
            </Button>
          </div>
        ) : (
          <Button variante="zweitrangig" className="px-3 py-1" onClick={() => setErfassen(true)}>
            Bezahlt
          </Button>
        )}
        {bezahlt.isError && <p className="mt-1 text-xs text-red-600">{meldungAus(bezahlt.error)}</p>}
      </td>
    </tr>
  )
}
