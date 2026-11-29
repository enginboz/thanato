import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import type { AuftragStatus } from '../api/client'
import { useAuftraege } from '../api/hooks'
import { Button, Laedt, Seitenkopf, StatusAbzeichen } from '../components/ui'
import { datum, euro, heuteIso } from '../lib/format'
import { terminText } from '../lib/wiedervorlage'

type Filter = AuftragStatus | 'wiedervorlage'

const FILTER: { wert?: Filter; text: string }[] = [
  { text: 'Alle' },
  { wert: 'erfasst', text: 'Erfasst' },
  { wert: 'freigegeben', text: 'Freigegeben' },
  { wert: 'versendet', text: 'Versendet' },
  { wert: 'bezahlt', text: 'Bezahlt' },
  { wert: 'ausgebucht', text: 'Ausgebucht' },
  { wert: 'wiedervorlage', text: 'Wiedervorlage' },
]

function alsFilter(wert: string | null): Filter | undefined {
  return FILTER.find((f) => f.wert === wert)?.wert
}

export function AuftraegeSeite() {
  const [parameter] = useSearchParams()
  const [filter, setFilter] = useState<Filter | undefined>(alsFilter(parameter.get('filter')))
  const [suche, setSuche] = useState('')
  const nurWiedervorlage = filter === 'wiedervorlage'
  const status = nurWiedervorlage ? undefined : filter
  const { data: auftraege, isLoading, isFetching } = useAuftraege(status, suche.trim(), nurWiedervorlage)
  const navigate = useNavigate()
  const heute = heuteIso()

  return (
    <div className="space-y-6">
      <Seitenkopf
        titel="Aufträge"
        unterzeile="Alle Leichenschauen und ihr Abrechnungsstand"
        aktion={<Button onClick={() => navigate('/auftraege/neu')}>Neuer Auftrag</Button>}
      />

      <div className="flex flex-wrap items-center gap-3">
        <div className="flex rounded-lg border border-slate-200 bg-white p-0.5" role="tablist">
          {FILTER.map((f) => (
            <button
              key={f.text}
              role="tab"
              aria-selected={filter === f.wert}
              onClick={() => setFilter(f.wert)}
              className={`rounded-md px-3 py-1.5 text-sm ${filter === f.wert ? 'bg-slate-100 font-medium' : 'text-slate-600 hover:text-slate-900'}`}
            >
              {f.text}
            </button>
          ))}
        </div>
        <input
          type="search"
          placeholder="Name oder Auftragsnummer suchen"
          aria-label="Suche"
          value={suche}
          onChange={(e) => setSuche(e.target.value)}
          className="w-72 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-akzent-600 focus:ring-2 focus:ring-akzent-50"
        />
        {isFetching && !isLoading && <span className="text-sm text-slate-400">aktualisiert …</span>}
      </div>

      {isLoading ? (
        <Laedt />
      ) : !auftraege?.length ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
          <p className="font-medium">{suche || filter ? 'Keine passenden Aufträge' : 'Noch keine Aufträge'}</p>
          {!suche && !filter && (
            <p className="mt-1 text-sm text-slate-500">Lege die erste Leichenschau über „Neuer Auftrag“ an.</p>
          )}
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-4 py-3 font-medium">Nr.</th>
                <th className="px-4 py-3 font-medium">Datum</th>
                <th className="px-4 py-3 font-medium">Verstorbene Person</th>
                <th className="px-4 py-3 font-medium">Rechnung an</th>
                <th className="px-4 py-3 font-medium">Status</th>
                {nurWiedervorlage ? (
                  <th className="px-4 py-3 font-medium">Wiedervorlage</th>
                ) : (
                  <th className="px-4 py-3 text-right font-medium">Betrag</th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {auftraege.map((a) => (
                <tr
                  key={a.id}
                  onClick={() => navigate(`/auftraege/${a.id}`)}
                  className="cursor-pointer hover:bg-slate-50"
                >
                  <td className="px-4 py-3 font-medium tabular-nums">
                    <Link to={`/auftraege/${a.id}`} onClick={(e) => e.stopPropagation()}>
                      {a.nummer}
                    </Link>
                  </td>
                  <td className="px-4 py-3 tabular-nums">{datum(a.datum)}</td>
                  <td className="px-4 py-3">{a.verstorbene}</td>
                  <td className="px-4 py-3 text-slate-600">{a.empfaenger ?? <span className="text-amber-700">offen</span>}</td>
                  <td className="px-4 py-3">
                    <StatusAbzeichen status={a.status} />
                    {!!a.tage_ueberfaellig && (
                      <span className={`block text-xs font-medium ${a.mahnpause ? 'text-slate-500' : 'text-red-700'}`}>
                        {a.tage_ueberfaellig} Tage überfällig{a.mahnpause && ' · pausiert'}
                      </span>
                    )}
                    {a.wiedervorlage_am && !nurWiedervorlage && (
                      <span className={`block text-xs ${a.wiedervorlage_faellig ? 'font-medium text-amber-700' : 'text-slate-500'}`}>
                        Wiedervorlage {terminText(a.wiedervorlage_am, heute)}
                      </span>
                    )}
                  </td>
                  {nurWiedervorlage ? (
                    <td className="max-w-xs px-4 py-3">
                      {a.wiedervorlage_am && (
                        <span className={`block ${a.wiedervorlage_faellig ? 'font-medium text-amber-700' : 'text-slate-600'}`}>
                          {terminText(a.wiedervorlage_am, heute)}
                        </span>
                      )}
                      {a.wiedervorlage_notiz && (
                        <span className="line-clamp-2 text-slate-600" title={a.wiedervorlage_notiz}>
                          {a.wiedervorlage_notiz}
                        </span>
                      )}
                    </td>
                  ) : (
                    <td className="px-4 py-3 text-right tabular-nums">{a.summe ? euro(a.summe) : '–'}</td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

/** Fehlgeschlagene Buchungen in Actual – etwa weil die Kategorie fürs neue Jahr noch fehlt. */
