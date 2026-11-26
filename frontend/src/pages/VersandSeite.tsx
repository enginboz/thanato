import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Bereit, Versand } from '../api/client'
import {
  useBriefeDrucken,
  useMailEinstellungen,
  useSammelFreigabe,
  useStammdaten,
  useVersandAktion,
  useVersandUebersicht,
} from '../api/hooks'
import { Button, Hinweis, Karte, Kontrollkaestchen, Laedt, Seitenkopf } from '../components/ui'
import { druckText } from '../lib/druckliste'
import { stufeText } from '../lib/mahnung'
import { meldungAus } from '../lib/fehler'
import { datum, euro } from '../lib/format'

const termin = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '–'

const WEG = { email: 'E-Mail', post: 'Post' } as const

export function VersandSeite() {
  const { data, isLoading, error } = useVersandUebersicht()
  if (isLoading) return <Laedt />
  if (!data) return <Hinweis art="fehler">{meldungAus(error, 'Versandübersicht konnte nicht geladen werden')}</Hinweis>
  return (
    <div className="space-y-6">
      <Seitenkopf titel="Versand" unterzeile="Rechnungen prüfen, freigeben und den Versand verfolgen" />
      <Kontrolle />
      <Freigabe bereit={data.bereit} />
      {data.probleme.length > 0 && <Probleme versaende={data.probleme} />}
      {data.zu_drucken.length > 0 && <Druckliste briefe={data.zu_drucken} />}
      <Geplant versaende={data.geplant} />
      <Versendet versaende={data.versendet} />
    </div>
  )
}

/** Was gerade wirklich auf die Rechnungen kommt – Lehre aus veralteter Server-Konfiguration. */
function Kontrolle() {
  const { data: praxis } = useStammdaten()
  const { data: mail } = useMailEinstellungen()
  if (!praxis) return <Hinweis art="fehler">Praxisdaten fehlen – ohne sie kann nichts versendet werden.</Hinweis>
  return (
    <div className="flex flex-wrap gap-x-8 gap-y-1 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
      <span>
        Absender: <strong className="text-slate-900">{praxis.praxisname}</strong>
      </span>
      <span>
        Konto: <strong className="text-slate-900">{praxis.kontoinhaber || praxis.praxisname}</strong> · {praxis.iban}
      </span>
      <span>
        E-Mail:{' '}
        {mail?.modus === 'smtp' ? (
          <strong className="text-slate-900">{mail.absender ?? 'nicht eingerichtet'}</strong>
        ) : (
          <strong className="text-amber-700">Fake-Modus (nichts wird verschickt)</strong>
        )}
      </span>
      <Link to="/einstellungen/praxis" className="ml-auto text-akzent-700 hover:underline">
        ändern
      </Link>
    </div>
  )
}

// --- Freigabe ------------------------------------------------------------------------------

function Freigabe({ bereit }: { bereit: Bereit[] }) {
  const freigebbar = bereit.filter((b) => !b.hindernis)
  // Unauffällige Aufträge sind vorausgewählt, Aufträge mit Hinweisen muss man bewusst anhaken.
  const [auswahl, setAuswahl] = useState<Set<string>>(
    () => new Set(freigebbar.filter((b) => b.warnungen.length === 0).map((b) => b.auftrag_id)),
  )
  const [sofort, setSofort] = useState(false)
  const freigabe = useSammelFreigabe()
  const gewaehlt = freigebbar.filter((b) => auswahl.has(b.auftrag_id))

  const umschalten = (id: string) =>
    setAuswahl((alt) => {
      const neu = new Set(alt)
      if (neu.has(id)) neu.delete(id)
      else neu.add(id)
      return neu
    })

  return (
    <Karte
      titel="Bereit zur Freigabe"
      beschreibung="Freigegebene Rechnungen gehen zum angezeigten Termin hinaus und lassen sich bis dahin abbrechen."
    >
      {bereit.length === 0 ? (
        <p className="text-sm text-slate-500">Keine Aufträge, die auf Freigabe warten.</p>
      ) : (
        <div className="space-y-4">
          <Tabelle kopf={['', 'Nr.', 'Verstorbene Person', 'Rechnung an', 'Weg', 'Betrag', 'Versand', '']}>
            {bereit.map((b) => (
              <tr key={b.auftrag_id} className={b.hindernis ? 'text-slate-400' : undefined}>
                <td className="px-3 py-2">
                  <input
                    type="checkbox"
                    aria-label={`Auftrag ${b.auftragsnummer} auswählen`}
                    disabled={!!b.hindernis}
                    checked={auswahl.has(b.auftrag_id)}
                    onChange={() => umschalten(b.auftrag_id)}
                    className="h-4 w-4 accent-akzent-600"
                  />
                </td>
                <td className="px-3 py-2 tabular-nums">
                  <Link to={`/auftraege/${b.auftrag_id}`} className="hover:underline">
                    {b.auftragsnummer}
                  </Link>
                </td>
                <td className="px-3 py-2">
                  {b.verstorbene}
                  <span className="block text-xs text-slate-500">Leichenschau {datum(b.datum)}</span>
                </td>
                <td className="px-3 py-2">
                  {b.empfaenger ?? '–'}
                  {b.hindernis && <span className="block text-xs text-red-600">{b.hindernis}</span>}
                  {b.warnungen.map((w) => (
                    <span key={w} className="mt-1 mr-1 inline-block rounded bg-amber-50 px-1.5 py-0.5 text-xs text-amber-800">
                      ⚠ {w}
                    </span>
                  ))}
                </td>
                <td className="px-3 py-2 whitespace-nowrap">{b.weg ? WEG[b.weg] : '–'}</td>
                <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums">{euro(b.summe)}</td>
                <td className="px-3 py-2 whitespace-nowrap">
                  {b.weg === 'post' ? 'Druckliste' : sofort ? 'sofort' : termin(b.termin)}
                </td>
                <td className="px-3 py-2">
                  {!b.hindernis && (
                    <a href={`/api/auftraege/${b.auftrag_id}/rechnungsvorschau.pdf`} target="_blank" rel="noreferrer" className="text-akzent-700 hover:underline">
                      Vorschau
                    </a>
                  )}
                </td>
              </tr>
            ))}
          </Tabelle>
          {freigabe.data && (
            <Hinweis art={freigabe.data.every((e) => e.ok) ? 'erfolg' : 'fehler'}>
              <ul>
                {freigabe.data.map((e) => (
                  <li key={e.auftrag_id}>
                    {e.ok ? '✓' : '✗'} {e.meldung}
                  </li>
                ))}
              </ul>
            </Hinweis>
          )}
          {freigabe.isError && <Hinweis art="fehler">{meldungAus(freigabe.error)}</Hinweis>}
          <div className="flex flex-wrap items-center justify-end gap-4">
            <Kontrollkaestchen
              label="E-Mails sofort senden (Wartefrist ignorieren)"
              checked={sofort}
              onChange={(e) => setSofort(e.target.checked)}
            />
            <Button
              disabled={gewaehlt.length === 0 || freigabe.isPending}
              onClick={() =>
                freigabe.mutate(
                  { auftragIds: gewaehlt.map((b) => b.auftrag_id), sofort },
                  { onSuccess: () => setAuswahl(new Set()) },
                )
              }
            >
              {gewaehlt.length === 1 ? '1 Rechnung freigeben' : `${gewaehlt.length} Rechnungen freigeben`}
            </Button>
          </div>
        </div>
      )}
    </Karte>
  )
}

// --- Laufende und erledigte Versände ---------------------------------------------------------

function Tabelle({ kopf, children }: { kopf: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 text-left text-slate-500">
          <tr>
            {kopf.map((k, i) => (
              <th key={i} className="px-3 py-2 font-normal">
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  )
}

function Empfaenger({ v }: { v: Versand }) {
  return (
    <>
      {v.empfaenger[0] === 'Zur Weiterleitung an die Angehörigen' ? v.empfaenger[1] : v.empfaenger[0]}
      {v.empfaenger_email && <span className="block text-xs text-slate-500">{v.empfaenger_email}</span>}
    </>
  )
}

function Rechnung({ v }: { v: Versand }) {
  return (
    <>
      {stufeText(v.mahnstufe) && <span className="block text-xs font-medium text-amber-800">{stufeText(v.mahnstufe)}</span>}
      <a href={`/api/versand/${v.id}/pdf`} target="_blank" rel="noreferrer" className="hover:underline">
        {v.rechnungsnummer}
      </a>
      <Link to={`/auftraege/${v.auftrag_id}`} className="block text-xs text-slate-500 hover:underline">
        {v.verstorbene}
      </Link>
    </>
  )
}

function Geplant({ versaende }: { versaende: Versand[] }) {
  const aktion = useVersandAktion()
  return (
    <Karte titel="Geplant" beschreibung="Werden zum Termin automatisch per E-Mail versendet.">
      {versaende.length === 0 ? (
        <p className="text-sm text-slate-500">Nichts geplant.</p>
      ) : (
        <Tabelle kopf={['Termin', 'Rechnung', 'An', 'Betrag', '']}>
          {versaende.map((v) => (
            <tr key={v.id}>
              <td className="px-3 py-2 whitespace-nowrap">{v.status === 'in_arbeit' ? 'wird gerade versendet' : termin(v.geplant_fuer)}</td>
              <td className="px-3 py-2">
                <Rechnung v={v} />
              </td>
              <td className="px-3 py-2">
                <Empfaenger v={v} />
              </td>
              <td className="px-3 py-2 text-right tabular-nums">{euro(v.summe)}</td>
              <td className="px-3 py-2 text-right">
                {v.status === 'geplant' && (
                  <Button variante="gefahr" className="px-3 py-1" disabled={aktion.isPending} onClick={() => aktion.mutate({ versandId: v.id, aktion: 'abbrechen' })}>
                    Abbrechen
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </Tabelle>
      )}
      {aktion.isError && <p className="mt-2 text-sm text-red-600">{meldungAus(aktion.error)}</p>}
    </Karte>
  )
}

function vorTagen(iso: string): string {
  const tage = Math.round((Date.now() - new Date(iso).getTime()) / 86_400_000)
  return tage <= 0 ? 'heute' : tage === 1 ? 'gestern' : `vor ${tage} Tagen`
}

function Druckliste({ briefe }: { briefe: Versand[] }) {
  const [auswahl, setAuswahl] = useState<Set<string>>(() => new Set(briefe.map((b) => b.id)))
  const drucken = useBriefeDrucken()
  const aktion = useVersandAktion()
  const ausgewaehlt = briefe.filter((b) => auswahl.has(b.id))
  const gedruckt = ausgewaehlt.filter((b) => b.gedruckt_am)

  async function alsVersendet() {
    for (const b of gedruckt) await aktion.mutateAsync({ versandId: b.id, aktion: 'als-versendet' })
  }

  return (
    <Karte
      titel="Zu drucken"
      beschreibung="Briefe mit Begleitschreiben. Gibt es noch keine Rechnung, entsteht sie beim ersten Druck mit dem heutigen Datum. Nach dem Eintüten als versendet erfassen."
    >
      <Tabelle kopf={['', 'Rechnung', 'An', 'Leichenschau', 'Stand', 'Betrag', '']}>
        {briefe.map((b) => (
          <tr key={b.id}>
            <td className="px-3 py-2">
              <input
                type="checkbox"
                aria-label={`${b.rechnungsnummer} auswählen`}
                checked={auswahl.has(b.id)}
                onChange={() =>
                  setAuswahl((alt) => {
                    const neu = new Set(alt)
                    if (neu.has(b.id)) neu.delete(b.id)
                    else neu.add(b.id)
                    return neu
                  })
                }
                className="h-4 w-4 accent-akzent-600"
              />
            </td>
            <td className="px-3 py-2">
              <Rechnung v={b} />
            </td>
            <td className="px-3 py-2">{b.empfaenger.join(', ')}</td>
            <td className="px-3 py-2 whitespace-nowrap">{vorTagen(b.leichenschau)}</td>
            <td className="px-3 py-2 whitespace-nowrap">
              {b.gedruckt_am ? (
                <span className="text-amber-700">gedruckt {new Date(b.gedruckt_am).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })}</span>
              ) : (
                <span className="text-slate-500">wartet</span>
              )}
            </td>
            <td className="px-3 py-2 text-right tabular-nums">{euro(b.summe)}</td>
            <td className="px-3 py-2 text-right">
              <Button variante="leise" className="px-2 py-1" onClick={() => aktion.mutate({ versandId: b.id, aktion: 'abbrechen' })}>
                Abbrechen
              </Button>
            </td>
          </tr>
        ))}
      </Tabelle>
      {(drucken.isError || aktion.isError) && <p className="mt-2 text-sm text-red-600">{meldungAus(drucken.error ?? aktion.error)}</p>}
      <div className="mt-4 flex justify-end gap-3">
        <Button
          variante="zweitrangig"
          disabled={ausgewaehlt.length === 0 || drucken.isPending}
          onClick={() => drucken.mutate(ausgewaehlt.map((b) => b.id))}
        >
          {druckText(ausgewaehlt.length, gedruckt.length)}
        </Button>
        <Button disabled={gedruckt.length === 0 || aktion.isPending} onClick={() => void alsVersendet()}>
          {gedruckt.length === 1 ? '1 Brief als versendet erfassen' : `${gedruckt.length} Briefe als versendet erfassen`}
        </Button>
      </div>
    </Karte>
  )
}

function Probleme({ versaende }: { versaende: Versand[] }) {
  const aktion = useVersandAktion()
  return (
    <Karte titel="Probleme" beschreibung="Diese Versände brauchen eine Entscheidung.">
      <div className="space-y-3">
        {versaende.map((v) => (
          <div key={v.id} className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm">
            <p className="font-medium">
              {v.rechnungsnummer} an {v.empfaenger_email ?? v.empfaenger[0]} –{' '}
              {v.status === 'unklar' ? 'Versand unterbrochen, Ausgang unklar' : `nach ${v.versuche} Versuchen fehlgeschlagen`}
            </p>
            {v.letzter_fehler && <p className="mt-1 text-red-700">{v.letzter_fehler}</p>}
            <div className="mt-3 flex gap-2">
              <Button className="px-3 py-1" disabled={aktion.isPending} onClick={() => aktion.mutate({ versandId: v.id, aktion: 'erneut' })}>
                Erneut senden
              </Button>
              <Button variante="zweitrangig" className="px-3 py-1" disabled={aktion.isPending} onClick={() => aktion.mutate({ versandId: v.id, aktion: 'als-versendet' })}>
                Ist angekommen
              </Button>
              <Button variante="gefahr" className="px-3 py-1" disabled={aktion.isPending} onClick={() => aktion.mutate({ versandId: v.id, aktion: 'abbrechen' })}>
                Abbrechen
              </Button>
            </div>
          </div>
        ))}
      </div>
      {aktion.isError && <p className="mt-2 text-sm text-red-600">{meldungAus(aktion.error)}</p>}
    </Karte>
  )
}

function Versendet({ versaende }: { versaende: Versand[] }) {
  return (
    <Karte titel="Zuletzt versendet" beschreibung="Die letzten 30 Tage. Der Link öffnet das archivierte, tatsächlich versendete PDF.">
      {versaende.length === 0 ? (
        <p className="text-sm text-slate-500">Noch nichts versendet.</p>
      ) : (
        <Tabelle kopf={['Am', 'Rechnung', 'An', 'Weg', 'Betrag']}>
          {versaende.map((v) => (
            <tr key={v.id}>
              <td className="px-3 py-2 whitespace-nowrap">{termin(v.gesendet_am)}</td>
              <td className="px-3 py-2">
                <Rechnung v={v} />
              </td>
              <td className="px-3 py-2">
                <Empfaenger v={v} />
              </td>
              <td className="px-3 py-2">{WEG[v.weg]}</td>
              <td className="px-3 py-2 text-right tabular-nums">{euro(v.summe)}</td>
            </tr>
          ))}
        </Tabelle>
      )}
    </Karte>
  )
}
