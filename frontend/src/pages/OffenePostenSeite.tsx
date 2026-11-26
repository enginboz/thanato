import { useState } from 'react'
import { Link } from 'react-router'
import type { Posten } from '../api/client'
import { useAusbuchen, useMahnpause, useMahnungenFreigeben, useOffenePosten, useRechnungBezahlt } from '../api/hooks'
import { Button, Feld, Hinweis, Karte, Laedt, Seitenkopf } from '../components/ui'
import { meldungAus } from '../lib/fehler'
import { datum, euro, heuteIso } from '../lib/format'
import { mahnStand, type Ton } from '../lib/mahnung'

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

      {data.anzahl_mahnung_faellig > 0 && <MahnungenFaellig posten={data.posten.filter((p) => p.mahnung.faellig)} />}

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
                  <th className="px-4 py-3 font-medium">Mahnung</th>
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

function MahnungenFaellig({ posten }: { posten: Posten[] }) {
  const [auswahl, setAuswahl] = useState<Set<string>>(() => new Set(posten.map((p) => p.rechnung_id)))
  const freigeben = useMahnungenFreigeben()
  const ausgewaehlt = posten.filter((p) => auswahl.has(p.rechnung_id))
  const fehlgeschlagen = freigeben.data?.filter((e) => !e.ok) ?? []

  return (
    <Karte
      titel="Mahnungen fällig"
      beschreibung="Vor der Freigabe bitte kurz den Kontoeingang prüfen. E-Mails gehen sofort hinaus, Briefe kommen in die Druckliste. Keine Gebühren."
    >
      <ul className="divide-y divide-slate-100">
        {posten.map((p) => (
          <li key={p.rechnung_id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
            <input
              type="checkbox"
              aria-label={`${p.rechnungsnummer} auswählen`}
              checked={auswahl.has(p.rechnung_id)}
              onChange={() =>
                setAuswahl((alt) => {
                  const neu = new Set(alt)
                  if (neu.has(p.rechnung_id)) neu.delete(p.rechnung_id)
                  else neu.add(p.rechnung_id)
                  return neu
                })
              }
              className="h-4 w-4 accent-akzent-600"
            />
            <span className="w-40 font-medium">{p.mahnung.naechste === 'mahnung' ? 'Mahnung' : 'Zahlungserinnerung'}</span>
            <span className="w-28">{p.rechnungsnummer}</span>
            <span className="flex-1">
              {p.empfaenger} <span className="text-slate-500">· {p.empfaenger_email ? 'E-Mail' : 'Post'}</span>
            </span>
            <span className="text-slate-500">{p.tage_ueberfaellig} Tage überfällig</span>
            <span className="w-24 text-right tabular-nums">{euro(p.summe)}</span>
          </li>
        ))}
      </ul>
      {freigeben.isError && <p className="mt-2 text-sm text-red-600">{meldungAus(freigeben.error)}</p>}
      {fehlgeschlagen.map((e) => (
        <p key={e.rechnung_id} className="mt-2 text-sm text-red-600">
          {e.meldung}
        </p>
      ))}
      <div className="mt-4 flex justify-end">
        <Button disabled={ausgewaehlt.length === 0 || freigeben.isPending} onClick={() => freigeben.mutate(ausgewaehlt.map((p) => p.rechnung_id))}>
          {ausgewaehlt.length === 1 ? '1 Mahnschreiben freigeben' : `${ausgewaehlt.length} Mahnschreiben freigeben`}
        </Button>
      </div>
    </Karte>
  )
}

const TON: Record<Ton, string> = {
  neutral: 'text-slate-600',
  faellig: 'font-medium text-amber-800',
  laeuft: 'text-sky-800',
  ende: 'font-medium text-rose-800',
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
  const [modus, setModus] = useState<'bezahlt' | 'ausbuchen' | null>(null)
  const [am, setAm] = useState(heuteIso())
  const [grund, setGrund] = useState('')
  const bezahlt = useRechnungBezahlt()
  const ausbuchen = useAusbuchen()
  const pause = useMahnpause()
  const fehler = bezahlt.error ?? ausbuchen.error ?? pause.error
  const stand = mahnStand(p.mahnung)
  const ids = { auftragId: p.auftrag_id, rechnungId: p.rechnung_id }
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
      <td className="px-4 py-3">
        <span className={TON[stand.ton]}>{stand.text}</span>
        {p.mahnung.laufend && (
          <a href={`/api/versand/${p.mahnung.laufend.versand_id}/pdf`} target="_blank" rel="noreferrer" className="block text-xs text-akzent-700 hover:underline">
            ansehen
          </a>
        )}
        {!p.mahnung.laufend && p.mahnung.zuletzt && (
          <a href={`/api/versand/${p.mahnung.zuletzt.versand_id}/pdf`} target="_blank" rel="noreferrer" className="block text-xs text-akzent-700 hover:underline">
            letztes Schreiben
          </a>
        )}
      </td>
      <td className="px-4 py-3 text-right tabular-nums">{euro(p.summe)}</td>
      <td className="px-4 py-3 text-right">
        {modus === 'bezahlt' && (
          <div className="flex items-end justify-end gap-2">
            <Feld label="Eingang am" type="date" name={`bezahlt_${p.rechnung_id}`} value={am} onChange={(e) => setAm(e.target.value)} />
            <Button className="px-3 py-2" disabled={bezahlt.isPending} onClick={() => bezahlt.mutate({ ...ids, am })}>
              OK
            </Button>
            <Button variante="leise" className="px-2 py-2" onClick={() => setModus(null)}>
              ×
            </Button>
          </div>
        )}
        {modus === 'ausbuchen' && (
          <div className="flex items-end justify-end gap-2">
            <Feld label="Grund" name={`grund_${p.rechnung_id}`} placeholder="z. B. Nachlass überschuldet" value={grund} onChange={(e) => setGrund(e.target.value)} />
            <Button variante="gefahr" className="px-3 py-2" disabled={!grund.trim() || ausbuchen.isPending} onClick={() => ausbuchen.mutate({ ...ids, grund })}>
              Ausbuchen
            </Button>
            <Button variante="leise" className="px-2 py-2" onClick={() => setModus(null)}>
              ×
            </Button>
          </div>
        )}
        {!modus && (
          <div className="flex flex-col items-end gap-1">
            <Button variante="zweitrangig" className="px-3 py-1" onClick={() => setModus('bezahlt')}>
              Bezahlt
            </Button>
            {p.tage_ueberfaellig > 0 && (
              <span className="flex gap-2 whitespace-nowrap text-xs">
                <button className="text-slate-500 hover:text-slate-900 hover:underline" disabled={pause.isPending} onClick={() => pause.mutate({ ...ids, pausiert: !p.mahnung.pausiert })}>
                  {p.mahnung.pausiert ? 'Mahnen fortsetzen' : 'Mahnen pausieren'}
                </button>
                <button className="text-slate-500 hover:text-rose-800 hover:underline" onClick={() => setModus('ausbuchen')}>
                  Ausbuchen
                </button>
              </span>
            )}
          </div>
        )}
        {fehler && <p className="mt-1 text-xs text-red-600">{meldungAus(fehler)}</p>}
      </td>
    </tr>
  )
}
