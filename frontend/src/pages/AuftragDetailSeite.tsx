import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import type { Auftrag, Rechnung } from '../api/client'
import {
  useAuftrag,
  useFahrstreckeBerechnen,
  useRechnungBezahlt,
  useRechnungErstellen,
  useRechnungStornieren,
  useRechnungsvorschau,
} from '../api/hooks'
import { Button, Feld, Hinweis, Karte, Laedt, Seitenkopf, StatusAbzeichen } from '../components/ui'
import { meldungAus } from '../lib/fehler'
import { datum, euro, heuteIso, zeitpunkt } from '../lib/format'

const GESCHLECHT = { maennlich: 'männlich', weiblich: 'weiblich', divers: 'divers', unbekannt: 'unbekannt' }

export function AuftragDetailSeite() {
  const { id } = useParams()
  const { data: auftrag, isLoading, error } = useAuftrag(id)
  if (isLoading) return <Laedt />
  if (!auftrag) return <Hinweis art="fehler">{meldungAus(error, 'Auftrag nicht gefunden')}</Hinweis>

  const v = auftrag.verstorbene
  return (
    <div className="space-y-6">
      <Link to="/" className="text-sm text-slate-500 hover:text-slate-900">
        ← Alle Aufträge
      </Link>
      <Seitenkopf
        titel={
          <span className="flex items-center gap-3">
            Auftrag {auftrag.nummer} <StatusAbzeichen status={auftrag.status} />
          </span>
        }
        unterzeile={`${v.nachname}, ${v.vorname} · Leichenschau am ${datum(auftrag.datum)} um ${auftrag.uhrzeit.slice(0, 5)} Uhr`}
        aktion={
          <Link
            to={`/auftraege/${auftrag.id}/bearbeiten`}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Bearbeiten
          </Link>
        }
      />

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <RechnungsBereich auftrag={auftrag} />
          <Karte titel="Angaben">
            <dl className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
              <Angabe titel="Verstorbene Person">
                {v.vorname} {v.nachname}
                <br />* {datum(v.geburtsdatum)}, {GESCHLECHT[v.geschlecht]}
              </Angabe>
              <Angabe titel="Meldeadresse">
                {auftrag.meldeadresse_art === 'wie_einsatzort' ? (
                  'wie Einsatzort'
                ) : auftrag.meldeadresse ? (
                  <>
                    {auftrag.meldeadresse.strasse} {auftrag.meldeadresse.hausnummer}
                    <br />
                    {auftrag.meldeadresse.plz} {auftrag.meldeadresse.ort}
                  </>
                ) : (
                  'unbekannt'
                )}
              </Angabe>
              <Angabe titel="Einsatzort">
                {auftrag.einsatzort.strasse} {auftrag.einsatzort.hausnummer}
                <br />
                {auftrag.einsatzort.plz} {auftrag.einsatzort.ort}
              </Angabe>
              <Angabe titel="Fahrstrecke">
                <Fahrstrecke auftrag={auftrag} />
              </Angabe>
              <Angabe titel="Rechnung an">
                {auftrag.empfaenger ? (
                  <>
                    {auftrag.empfaenger.bezeichnung}
                    <span className="text-slate-500">{auftrag.empfaenger.automatisch ? ' (automatisch)' : ' (gewählt)'}</span>
                    {auftrag.empfaenger.email && <span className="block text-slate-500">{auftrag.empfaenger.email}</span>}
                  </>
                ) : (
                  <span className="text-amber-700">noch offen</span>
                )}
              </Angabe>
              <Angabe titel="Bestattungsinstitut">{auftrag.bestattungsinstitut?.name ?? '–'}</Angabe>
              <Angabe titel="Besondere Todesumstände">{auftrag.besondere_umstaende ? 'ja (GOÄ-Nr. 102)' : 'nein'}</Angabe>
              {auftrag.bemerkung && (
                <Angabe titel="Bemerkung" breit>
                  <span className="whitespace-pre-line">{auftrag.bemerkung}</span>
                </Angabe>
              )}
            </dl>
          </Karte>
          {auftrag.angehoerige.length > 0 && (
            <Karte titel="Angehörige">
              <ul className="divide-y divide-slate-100 text-sm">
                {auftrag.angehoerige.map((a) => (
                  <li key={a.id} className="py-3 first:pt-0 last:pb-0">
                    <p className="font-medium">
                      {[a.vorname, a.nachname].filter(Boolean).join(' ')}
                      {a.verwandtschaft && <span className="font-normal text-slate-500"> · {a.verwandtschaft}</span>}
                      {a.ist_rechnungsempfaenger && (
                        <span className="ml-2 rounded-full bg-akzent-50 px-2 py-0.5 text-xs text-akzent-700">Rechnungsempfänger</span>
                      )}
                    </p>
                    <p className="text-slate-600">
                      {[a.strasse && `${a.strasse} ${a.hausnummer}, ${a.plz} ${a.ort}`, a.telefon, a.email].filter(Boolean).join(' · ') ||
                        'keine Kontaktdaten'}
                    </p>
                  </li>
                ))}
              </ul>
            </Karte>
          )}
        </div>

        <div className="lg:col-span-2">
          <Karte titel="Verlauf">
            <ol className="space-y-3 text-sm">
              {auftrag.verlauf.map((e, i) => (
                <li key={i} className="border-l-2 border-slate-200 pl-3">
                  <p>{e.text}</p>
                  <p className="text-xs text-slate-500">
                    {zeitpunkt(e.zeitpunkt)}
                    {e.benutzer && ` · ${e.benutzer}`}
                  </p>
                </li>
              ))}
            </ol>
          </Karte>
        </div>
      </div>
    </div>
  )
}

function Angabe({ titel, breit, children }: { titel: string; breit?: boolean; children: ReactNode }) {
  return (
    <div className={breit ? 'sm:col-span-2' : undefined}>
      <dt className="text-slate-500">{titel}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  )
}

function Fahrstrecke({ auftrag }: { auftrag: Auftrag }) {
  const berechnen = useFahrstreckeBerechnen()
  return (
    <div>
      {auftrag.fahrstrecke_km != null ? (
        <>
          {auftrag.fahrstrecke_km} km{' '}
          <span className="text-slate-500">({auftrag.fahrstrecke_quelle === 'berechnet' ? 'berechnet' : 'manuell eingetragen'})</span>
        </>
      ) : (
        <span className="text-amber-700">noch nicht ermittelt</span>
      )}
      {auftrag.status === 'erfasst' && (
        <button
          className="ml-2 text-akzent-700 hover:underline disabled:opacity-60"
          disabled={berechnen.isPending}
          onClick={() => berechnen.mutate(auftrag.id)}
        >
          {berechnen.isPending ? 'berechne …' : auftrag.fahrstrecke_km != null ? 'neu berechnen' : 'berechnen'}
        </button>
      )}
      {berechnen.isError && <p className="mt-1 text-red-600">{meldungAus(berechnen.error)}</p>}
    </div>
  )
}

// --- Rechnungen ----------------------------------------------------------------------------

function RechnungsBereich({ auftrag }: { auftrag: Auftrag }) {
  const kannErstellen = auftrag.erlaubte_aktionen.includes('Rechnung erstellen')
  const rechnungen = [...auftrag.rechnungen].reverse()
  return (
    <Karte titel="Rechnung">
      <div className="space-y-6">
        {kannErstellen && <RechnungErstellen auftrag={auftrag} />}
        {rechnungen.length > 0 && (
          <ul className="space-y-3">
            {rechnungen.map((r) => (
              <RechnungEintrag key={r.id} auftragId={auftrag.id} rechnung={r} />
            ))}
          </ul>
        )}
      </div>
    </Karte>
  )
}

function RechnungErstellen({ auftrag }: { auftrag: Auftrag }) {
  const [rechnungsdatum, setRechnungsdatum] = useState(heuteIso())
  const [abweichend, setAbweichend] = useState(false)
  const [fahrtkosten, setFahrtkosten] = useState('')
  const fahrtkostenWert = abweichend && fahrtkosten ? fahrtkosten.replace(',', '.') : undefined
  const vorschau = useRechnungsvorschau(auftrag.id, fahrtkostenWert, true)
  const erstellen = useRechnungErstellen()

  if (vorschau.isError) {
    return <Hinweis art="info">Noch keine Rechnung möglich: {meldungAus(vorschau.error)}</Hinweis>
  }
  if (!vorschau.data) return <Laedt />
  const v = vorschau.data

  return (
    <div className="space-y-4">
      <div className="rounded-lg bg-slate-50 p-4 text-sm">
        <p className="mb-2 text-slate-500">Rechnung an</p>
        <p className="whitespace-pre-line">{v.empfaenger.join('\n')}</p>
      </div>
      <table className="w-full text-sm">
        <thead className="text-left text-slate-500">
          <tr>
            <th className="pb-2 font-normal">Leistung</th>
            <th className="pb-2 text-right font-normal">Betrag</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {v.positionen.map((p, i) => (
            <tr key={i}>
              <td className="py-2">
                <span className="font-medium">{p.kurz}</span>
                <span className="block text-slate-500">{p.beschreibung}</span>
              </td>
              <td className="py-2 text-right align-top tabular-nums">{euro(p.betrag)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-slate-300">
            <td className="pt-2 font-semibold">Summe ({v.gebuehrenordnung})</td>
            <td className="pt-2 text-right font-semibold tabular-nums">{euro(v.summe)}</td>
          </tr>
        </tfoot>
      </table>

      <div className="grid items-end gap-4 sm:grid-cols-2">
        <Feld label="Rechnungsdatum" type="date" name="rechnungsdatum" value={rechnungsdatum} onChange={(e) => setRechnungsdatum(e.target.value)} />
        {abweichend ? (
          <Feld
            label="Fahrtkosten anteilig (€)"
            name="fahrtkosten"
            inputMode="decimal"
            placeholder="z. B. 5,12"
            hinweis="Ersetzt Wegegeld bzw. Reiseentschädigung"
            value={fahrtkosten}
            onChange={(e) => setFahrtkosten(e.target.value)}
          />
        ) : (
          <button className="pb-2 text-left text-sm text-akzent-700 hover:underline" onClick={() => setAbweichend(true)}>
            Fahrtkosten anteilig berechnen …
          </button>
        )}
      </div>

      {erstellen.isError && <Hinweis art="fehler">{meldungAus(erstellen.error, 'Rechnung konnte nicht erstellt werden')}</Hinweis>}
      <Button
        disabled={erstellen.isPending || vorschau.isFetching}
        onClick={() => erstellen.mutate({ auftragId: auftrag.id, rechnungsdatum, fahrtkosten: fahrtkostenWert })}
      >
        {erstellen.isPending ? 'Erstelle …' : `Rechnung über ${euro(v.summe)} erstellen`}
      </Button>
    </div>
  )
}

const RECHNUNG_STATUS = {
  offen: 'bg-amber-100 text-amber-800',
  bezahlt: 'bg-emerald-100 text-emerald-800',
  storniert: 'bg-slate-100 text-slate-500 line-through',
}

function RechnungEintrag({ auftragId, rechnung: r }: { auftragId: string; rechnung: Rechnung }) {
  const [modus, setModus] = useState<'bezahlt' | 'storno' | null>(null)
  const [am, setAm] = useState(heuteIso())
  const [grund, setGrund] = useState('')
  const bezahlt = useRechnungBezahlt()
  const storno = useRechnungStornieren()
  const fehler = bezahlt.error ?? storno.error

  return (
    <li className="rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-medium">
            {r.nummer} <span className={`ml-1 rounded-full px-2 py-0.5 text-xs font-medium ${RECHNUNG_STATUS[r.status]}`}>{r.status}</span>
          </p>
          <p className="text-sm text-slate-500">
            {datum(r.rechnungsdatum)} · {euro(r.summe)}
            {r.bezahlt_am && ` · bezahlt am ${datum(r.bezahlt_am)}`}
            {r.storno_grund && ` · storniert: ${r.storno_grund}`}
          </p>
        </div>
        <div className="flex gap-2">
          <a
            href={`/api/rechnungen/${r.id}/pdf`}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
          >
            PDF
          </a>
          {r.status === 'offen' && !modus && (
            <>
              <Button className="px-3 py-1.5" onClick={() => setModus('bezahlt')}>
                Bezahlt
              </Button>
              <Button variante="gefahr" className="px-3 py-1.5" onClick={() => setModus('storno')}>
                Stornieren
              </Button>
            </>
          )}
        </div>
      </div>

      {modus === 'bezahlt' && (
        <div className="mt-4 flex items-end gap-3">
          <Feld label="Zahlungseingang am" type="date" name="bezahlt_am" value={am} onChange={(e) => setAm(e.target.value)} />
          <Button disabled={bezahlt.isPending} onClick={() => bezahlt.mutate({ auftragId, rechnungId: r.id, am }, { onSuccess: () => setModus(null) })}>
            Bestätigen
          </Button>
          <Button variante="leise" onClick={() => setModus(null)}>
            Abbrechen
          </Button>
        </div>
      )}
      {modus === 'storno' && (
        <div className="mt-4 flex items-end gap-3">
          <Feld label="Grund" name="storno_grund" className="flex-1" placeholder="z. B. falscher Empfänger" value={grund} onChange={(e) => setGrund(e.target.value)} />
          <Button
            variante="gefahr"
            disabled={!grund.trim() || storno.isPending}
            onClick={() => storno.mutate({ auftragId, rechnungId: r.id, grund }, { onSuccess: () => setModus(null) })}
          >
            Stornieren
          </Button>
          <Button variante="leise" onClick={() => setModus(null)}>
            Abbrechen
          </Button>
        </div>
      )}
      {fehler && <p className="mt-2 text-sm text-red-600">{meldungAus(fehler)}</p>}
    </li>
  )
}
