import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import type { Startseite } from '../api/client'
import { useFehlgeschlageneBuchungen, useStartseite } from '../api/hooks'
import { BuchungsHinweis } from '../components/BuchungsHinweis'
import { UmstellenDialog } from '../components/UmstellenDialog'
import { Button, Hinweis, Karte, Laedt, Seitenkopf } from '../components/ui'
import { meldungAus } from '../lib/fehler'
import { datum, euro } from '../lib/format'
import { mahnTermin } from '../lib/mahnung'
import { AUFGABEN, MAX_FAELLE, anzahlText, sortiert, type StartFall } from '../lib/startseite'

/** Startseite: oben nur, was eine Handlung braucht – darunter, was man im Blick behalten sollte. */
export function StartSeite() {
  const { data, isLoading, error } = useStartseite()
  const { data: buchungsfehler } = useFehlgeschlageneBuchungen()
  const navigate = useNavigate()

  return (
    <div className="space-y-6">
      <Seitenkopf
        titel="Übersicht"
        unterzeile="Was zu tun ist – und was nur im Blick bleiben muss"
        aktion={<Button onClick={() => navigate('/auftraege/neu')}>Neuer Auftrag</Button>}
      />
      {isLoading && <Laedt />}
      {error && <Hinweis art="fehler">{meldungAus(error, 'Die Übersicht konnte nicht geladen werden')}</Hinweis>}
      {data && (
        <>
          {data.praxisdaten_fehlen && (
            <Hinweis art="info">
              Bevor Rechnungen erstellt werden können, fehlen noch die{' '}
              <Link to="/einstellungen/praxis" className="font-medium underline">
                Praxisdaten
              </Link>
              .
            </Hinweis>
          )}
          <ZuTun daten={data} buchungsfehler={(buchungsfehler?.length ?? 0) > 0} />
          <ImBlick daten={data} />
        </>
      )}
    </div>
  )
}

function ZuTun({ daten, buchungsfehler }: { daten: Startseite; buchungsfehler: boolean }) {
  const aufgaben = sortiert(daten.zu_tun)
  if (aufgaben.length === 0 && !buchungsfehler) {
    return (
      <Karte titel="Zu tun">
        <p className="text-sm text-emerald-800">Alles erledigt – gerade ist nichts zu tun.</p>
      </Karte>
    )
  }
  return (
    <Karte titel="Zu tun">
      <div className="space-y-6">
        <BuchungsHinweis />
        {aufgaben.map((a) => {
          const eintrag = AUFGABEN[a.art]
          return (
            <section key={a.art} aria-label={eintrag.titel}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-medium">
                  {eintrag.titel}
                  <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">{a.faelle.length}</span>
                </h3>
                {eintrag.ziel && (
                  <Link to={eintrag.ziel.pfad} className="text-sm text-akzent-700 hover:underline">
                    {eintrag.ziel.text} →
                  </Link>
                )}
              </div>
              <p className="mt-0.5 text-sm text-slate-500">{eintrag.beschreibung(daten.nachfassen_nach_tagen)}</p>
              <ul className="mt-2 divide-y divide-slate-100 rounded-lg border border-slate-200">
                {a.faelle.slice(0, MAX_FAELLE).map((f) => (
                  <FallZeile key={`${a.art}-${f.auftrag_id}-${f.hinweis}`} fall={f} />
                ))}
              </ul>
              {a.faelle.length > MAX_FAELLE && (
                <p className="mt-1 text-xs text-slate-500">
                  und {a.faelle.length - MAX_FAELLE} weitere{eintrag.ziel ? ' – ' : ''}
                  {eintrag.ziel && (
                    <Link to={eintrag.ziel.pfad} className="text-akzent-700 hover:underline">
                      alle anzeigen
                    </Link>
                  )}
                </p>
              )}
            </section>
          )
        })}
      </div>
    </Karte>
  )
}

function FallZeile({ fall: f }: { fall: StartFall }) {
  const [umstellen, setUmstellen] = useState(false)
  return (
    <li className="flex items-center hover:bg-slate-50">
      <Link to={`/auftraege/${f.auftrag_id}`} className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-3 gap-y-0.5 px-3 py-2 text-sm">
        <span className="w-12 font-medium tabular-nums">{f.auftragsnummer}</span>
        <span className="min-w-40">{f.verstorbene}</span>
        {f.hinweis && <span className="min-w-0 flex-1 text-slate-500">{f.hinweis}</span>}
      </Link>
      {f.institut && (
        <>
          <Button variante="zweitrangig" className="mr-2 shrink-0 px-3 py-1 text-xs" onClick={() => setUmstellen(true)}>
            An Angehörige umstellen …
          </Button>
          <UmstellenDialog offen={umstellen} auftragId={f.auftrag_id} institut={f.institut} onSchliessen={() => setUmstellen(false)} />
        </>
      )}
    </li>
  )
}

function ImBlick({ daten }: { daten: Startseite }) {
  const b = daten.im_blick
  const kacheln: { titel: string; wert: string; zusatz?: string; ziel?: string }[] = [
    {
      titel: 'Offen',
      wert: euro(b.offen_summe),
      zusatz: anzahlText(b.offen_anzahl, 'Rechnung', 'Rechnungen'),
      ziel: '/offene-posten',
    },
    {
      titel: 'Im Mahnverfahren',
      wert: String(b.mahnverfahren),
      zusatz: 'Schreiben unterwegs oder Frist läuft',
      ziel: '/offene-posten',
    },
    {
      titel: 'Zurückgestellt',
      wert: String(b.zurueckgestellt),
      zusatz: b.naechste_wiedervorlage ? `nächste Wiedervorlage: ${datum(b.naechste_wiedervorlage)}` : 'keine Wiedervorlage offen',
      ziel: '/auftraege?filter=wiedervorlage',
    },
    {
      titel: 'Institute im Verzug',
      wert: String(b.verzug),
      zusatz: `auch Behörden · nachfassen ab ${daten.nachfassen_nach_tagen} Tagen`,
      ziel: '/offene-posten',
    },
    {
      titel: 'Geplanter Versand',
      wert: String(b.geplant),
      zusatz: b.naechster_versand ? `nächster: ${mahnTermin(b.naechster_versand)}` : 'nichts geplant',
      ziel: '/versand',
    },
  ]
  return (
    <Karte titel="Im Blick" beschreibung="Nur zur Information – hier ist nichts zu tun.">
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {kacheln.map((k) => (
          <Link key={k.titel} to={k.ziel ?? '#'} className="rounded-lg border border-slate-200 px-4 py-3 hover:bg-slate-50">
            <p className="text-xs text-slate-500">{k.titel}</p>
            <p className="mt-1 text-xl font-semibold text-slate-800 tabular-nums">{k.wert}</p>
            {k.zusatz && <p className="mt-0.5 text-xs text-slate-500">{k.zusatz}</p>}
          </Link>
        ))}
      </div>
    </Karte>
  )
}
