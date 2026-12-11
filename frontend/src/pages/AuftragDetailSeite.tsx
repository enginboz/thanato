import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import type { Auftrag, Organisation, Rechnung } from '../api/client'
import {
  useAuftragFreigeben,
  useVersandAktion,
  useAnlageHochladen,
  useAnlageLoeschen,
  useAuftrag,
  useAusbuchen,
  useBeauftragungAntwort,
  useOrganisationen,
  useIch,
  useNotizHinzufuegen,
  useNotizLoeschen,
  useFahrstreckeBerechnen,
  useMahnpause,
  useMahnungenFreigeben,
  useRechnungErstellen,
  useRechnungStornieren,
  useRechnungsvorschau,
  useWiedervorlage,
} from '../api/hooks'
import { Button, Feld, Hinweis, Karte, Kontrollkaestchen, Laedt, Seitenkopf, StatusAbzeichen, Textbereich } from '../components/ui'
import { Dialog } from '../components/Dialog'
import { InstitutErmitteln } from '../components/InstitutErmitteln'
import { InstitutFeld } from '../components/InstitutFeld'
import { OrganisationFormular } from '../components/OrganisationFormular'
import { PauseFormular } from '../components/PauseFormular'
import { SelbstVerschicktFormular } from '../components/SelbstVerschicktFormular'
import { UmstellenDialog } from '../components/UmstellenDialog'
import { ZahlungDialog } from '../components/ZahlungDialog'
import { meldungAus } from '../lib/fehler'
import { datum, datumBerlin, euro, groesse, heuteIso, zeitpunkt } from '../lib/format'
import { TON_STIL, mahnStand, mahnTermin, stufeText } from '../lib/mahnung'
import { ORGANISATION_TYP, kontaktText } from '../lib/organisation'
import { SCHNELLWAHL, inTagen, terminText } from '../lib/wiedervorlage'

const GESCHLECHT = { maennlich: 'männlich', weiblich: 'weiblich', divers: 'divers', unbekannt: 'unbekannt' }

export function AuftragDetailSeite() {
  const { id } = useParams()
  const { data: auftrag, isLoading, error } = useAuftrag(id)
  if (isLoading) return <Laedt />
  if (!auftrag) return <Hinweis art="fehler">{meldungAus(error, 'Auftrag nicht gefunden')}</Hinweis>

  const v = auftrag.verstorbene
  return (
    <div className="space-y-6">
      <Link to="/auftraege" className="text-sm text-slate-500 hover:text-slate-900">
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
              {auftrag.beteiligte.length > 0 && (
                <Angabe titel="Beteiligte Stellen" breit>
                  <ul className="space-y-1">
                    {auftrag.beteiligte.map((o) => (
                      <li key={o.id}>
                        {o.name} <span className="text-slate-500">· {ORGANISATION_TYP[o.typ]}</span>
                        <span className="block text-slate-500">{kontaktText(o)}</span>
                      </li>
                    ))}
                  </ul>
                </Angabe>
              )}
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

        <div className="space-y-6 lg:col-span-2">
          <WiedervorlageKarte auftrag={auftrag} />
          <AnlagenKarte auftrag={auftrag} />
          <VerlaufKarte auftrag={auftrag} />
        </div>
      </div>
    </div>
  )
}

const ART_TEXT: Record<string, string> = { pdf: 'PDF', png: 'Bild', jpeg: 'Bild', gif: 'Bild', webp: 'Bild' }

/** Dateien zum Auftrag – Schreiben, Fotos, E-Mails als .eml. PDF und Bilder öffnen im Browser,
 *  alles andere wird heruntergeladen. */
function AnlagenKarte({ auftrag }: { auftrag: Auftrag }) {
  const [datei, setDatei] = useState<File | null>(null)
  const [beschreibung, setBeschreibung] = useState('')
  const [eingabeSchluessel, setEingabeSchluessel] = useState(0)
  const hochladen = useAnlageHochladen()
  const loeschen = useAnlageLoeschen()
  const fehler = hochladen.error ?? loeschen.error

  return (
    <Karte titel="Anlagen">
      <div className="space-y-2">
        {/* Eigener Knopf statt des nativen: dessen Beschriftung folgt der Browsersprache */}
        <label className="flex cursor-pointer flex-wrap items-center gap-3 text-sm">
          <span className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50">
            Datei wählen
          </span>
          <input
            key={eingabeSchluessel}
            type="file"
            aria-label="Datei auswählen"
            onChange={(e) => setDatei(e.target.files?.[0] ?? null)}
            className="sr-only"
          />
          <span className="min-w-0 truncate text-slate-500">{datei ? datei.name : 'Noch keine Datei gewählt'}</span>
        </label>
        {datei && (
          <div className="flex flex-wrap items-end gap-2">
            <Feld
              label="Beschreibung (optional)"
              name="anlage_beschreibung"
              className="min-w-0 flex-1"
              maxLength={255}
              placeholder="z. B. Absage der Betreuerin"
              value={beschreibung}
              onChange={(e) => setBeschreibung(e.target.value)}
            />
            <Button
              className="px-3 py-2"
              disabled={hochladen.isPending}
              onClick={() =>
                hochladen.mutate(
                  { auftragId: auftrag.id, datei, beschreibung },
                  {
                    onSuccess: () => {
                      setDatei(null)
                      setBeschreibung('')
                      setEingabeSchluessel((k) => k + 1)
                    },
                  },
                )
              }
            >
              {hochladen.isPending ? 'Lädt hoch …' : 'Hochladen'}
            </Button>
          </div>
        )}
        {fehler && <p className="text-sm text-red-600">{meldungAus(fehler)}</p>}
      </div>
      {auftrag.anlagen.length > 0 && (
        <ul className="mt-4 divide-y divide-slate-100 text-sm">
          {auftrag.anlagen.map((a) => (
            <li key={a.id} className="flex items-start justify-between gap-3 py-2">
              <span className="min-w-0">
                <a
                  href={`/api/anlagen/${a.id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="block truncate font-medium text-akzent-700 hover:underline"
                  title={a.dateiname}
                >
                  {a.dateiname}
                </a>
                {a.beschreibung && <span className="block text-slate-600">{a.beschreibung}</span>}
                <span className="block text-xs text-slate-500">
                  {ART_TEXT[a.art] ?? 'Datei (herunterladen)'} · {groesse(a.groesse)} · {zeitpunkt(a.erstellt_am)}
                  {a.benutzer && ` · ${a.benutzer}`}
                </span>
              </span>
              <button
                type="button"
                className="shrink-0 text-xs text-slate-400 hover:text-red-700 hover:underline"
                disabled={loeschen.isPending}
                onClick={() => {
                  if (window.confirm(`„${a.dateiname}“ löschen?`)) loeschen.mutate({ auftragId: auftrag.id, anlageId: a.id })
                }}
              >
                löschen
              </button>
            </li>
          ))}
        </ul>
      )}
    </Karte>
  )
}

/** Verlauf mit eigenen Notizen (z. B. E-Mail-Unterhaltung, Telefonat). Das Protokoll selbst ist
 *  unveränderlich; eigene Notizen lassen sich löschen. */
function VerlaufKarte({ auftrag }: { auftrag: Auftrag }) {
  const { data: ich } = useIch()
  const [text, setText] = useState('')
  const [wann, setWann] = useState('') // leer = jetzt
  const [wannOffen, setWannOffen] = useState(false)
  const hinzufuegen = useNotizHinzufuegen()
  const loeschen = useNotizLoeschen()
  const fehler = hinzufuegen.error ?? loeschen.error

  function speichern() {
    hinzufuegen.mutate(
      { auftragId: auftrag.id, text: text.trim(), zeitpunkt: wann ? new Date(wann).toISOString() : undefined },
      {
        onSuccess: () => {
          setText('')
          setWann('')
          setWannOffen(false)
        },
      },
    )
  }

  return (
    <Karte titel="Verlauf">
      <div className="mb-5 space-y-2">
        <Textbereich
          label="Notiz"
          name="notiz"
          rows={2}
          placeholder="z. B. E-Mail der Tochter: zahlt nach Erhalt des Erbscheins"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="flex flex-wrap items-end justify-between gap-2">
          {wannOffen ? (
            <Feld label="Wann" type="datetime-local" name="notiz_zeitpunkt" max={jetztLokal()} value={wann} onChange={(e) => setWann(e.target.value)} />
          ) : (
            <button type="button" className="text-xs text-slate-500 hover:text-slate-900 hover:underline" onClick={() => setWannOffen(true)}>
              Nicht jetzt passiert? Zeitpunkt angeben
            </button>
          )}
          <Button className="px-3 py-1.5" disabled={!text.trim() || hinzufuegen.isPending} onClick={speichern}>
            Notiz hinzufügen
          </Button>
        </div>
        {fehler && <p className="text-sm text-red-600">{meldungAus(fehler)}</p>}
      </div>
      <ol className="space-y-3 text-sm">
        {auftrag.verlauf.map((e) => (
          <li key={e.id} className={`border-l-2 pl-3 ${e.notiz ? 'border-akzent-600' : 'border-slate-200'}`}>
            <p className="whitespace-pre-line">{e.text}</p>
            <p className="flex flex-wrap items-center gap-x-1 text-xs text-slate-500">
              {zeitpunkt(e.zeitpunkt)}
              {e.benutzer && ` · ${e.benutzer}`}
              {e.notiz && <span className="rounded-full bg-akzent-50 px-1.5 text-akzent-700">Notiz</span>}
              {e.notiz && e.benutzer_id === ich?.id && (
                <button
                  type="button"
                  className="ml-1 text-slate-400 hover:text-red-700 hover:underline"
                  disabled={loeschen.isPending}
                  onClick={() => {
                    if (window.confirm('Diese Notiz löschen?')) loeschen.mutate({ auftragId: auftrag.id, ereignisId: e.id })
                  }}
                >
                  löschen
                </button>
              )}
            </p>
          </li>
        ))}
      </ol>
    </Karte>
  )
}

/** Jetzt als Wert für <input type="datetime-local"> (Ortszeit, ohne Sekunden). */
function jetztLokal(): string {
  const d = new Date()
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

function WiedervorlageKarte({ auftrag }: { auftrag: Auftrag }) {
  const w = auftrag.wiedervorlage
  const heute = heuteIso()
  const [modus, setModus] = useState<'setzen' | 'erledigen' | null>(null)
  const [am, setAm] = useState('')
  const [notiz, setNotiz] = useState('')
  const [vermerk, setVermerk] = useState('')
  const [neueAnlegen, setNeueAnlegen] = useState(false)
  const speichern = useWiedervorlage()

  function oeffnen(m: 'setzen' | 'erledigen') {
    setAm(m === 'setzen' && w ? w.am : inTagen(heute, 14))
    setNotiz(w?.notiz ?? '')
    setVermerk('')
    setNeueAnlegen(false)
    speichern.reset()
    setModus(m)
  }

  function absenden() {
    const neu = modus === 'setzen' || neueAnlegen
    speichern.mutate(
      {
        auftragId: auftrag.id,
        am: neu ? am : null,
        notiz: neu ? notiz.trim() : undefined,
        vermerk: modus === 'erledigen' ? vermerk.trim() : undefined,
      },
      { onSuccess: () => setModus(null) },
    )
  }

  const terminFelder = (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <Feld label="Am" type="date" name="wiedervorlage_am" min={heute} value={am} onChange={(e) => setAm(e.target.value)} />
        {SCHNELLWAHL.map((s) => (
          <button
            key={s.tage}
            type="button"
            onClick={() => setAm(inTagen(heute, s.tage))}
            className="rounded-md border border-slate-200 px-2 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
          >
            {s.text}
          </button>
        ))}
      </div>
      <Feld
        label="Notiz"
        name="wiedervorlage_notiz"
        maxLength={500}
        placeholder="z. B. Beim Nachlassgericht nach Erben fragen"
        value={notiz}
        onChange={(e) => setNotiz(e.target.value)}
      />
    </div>
  )

  return (
    <Karte
      titel="Wiedervorlage"
      aktion={
        !modus &&
        (w ? (
          <div className="flex gap-2">
            <Button className="px-3 py-1.5" onClick={() => oeffnen('erledigen')}>
              Erledigt …
            </Button>
            <Button variante="leise" className="px-3 py-1.5" onClick={() => oeffnen('setzen')}>
              Ändern
            </Button>
          </div>
        ) : (
          <Button variante="leise" className="px-3 py-1.5" onClick={() => oeffnen('setzen')}>
            Setzen
          </Button>
        ))
      }
    >
      {!modus &&
        (w ? (
          <div className="text-sm">
            <p className={w.faellig ? 'font-medium text-amber-700' : 'text-slate-700'}>{terminText(w.am, heute)}</p>
            {w.notiz && <p className="mt-1 whitespace-pre-line text-slate-600">{w.notiz}</p>}
          </div>
        ) : (
          <p className="text-sm text-slate-500">Keine – bei Bedarf einen Termin zum Nachfassen setzen.</p>
        ))}

      {modus === 'setzen' && terminFelder}

      {modus === 'erledigen' && (
        <div className="space-y-3">
          <Feld
            label="Ergebnis"
            name="wiedervorlage_vermerk"
            maxLength={500}
            placeholder="z. B. Amt angerufen, zahlt im Januar"
            hinweis="Kommt in den Verlauf"
            value={vermerk}
            onChange={(e) => setVermerk(e.target.value)}
          />
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 rounded border-slate-300 accent-akzent-600"
              checked={neueAnlegen}
              onChange={(e) => setNeueAnlegen(e.target.checked)}
            />
            Erneut vorlegen
          </label>
          {neueAnlegen && terminFelder}
        </div>
      )}

      {modus && (
        <div className="mt-4 flex gap-2">
          <Button disabled={speichern.isPending || ((modus === 'setzen' || neueAnlegen) && !am)} onClick={absenden}>
            {modus === 'setzen' ? 'Speichern' : 'Erledigt'}
          </Button>
          <Button variante="leise" onClick={() => setModus(null)}>
            Abbrechen
          </Button>
        </div>
      )}
      {speichern.error && <p className="mt-2 text-sm text-red-600">{meldungAus(speichern.error)}</p>}
    </Karte>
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

const termin = (iso: string) => new Date(iso).toLocaleString('de-DE', { dateStyle: 'full', timeStyle: 'short' })

const perPost = (auftrag: Auftrag) => !auftrag.empfaenger?.email

/** Was eine Freigabe bewirkt – E-Mail: Versand zum Termin, Brief: sofort in die Druckliste. */
function FreigabeText({ auftrag }: { auftrag: Auftrag }) {
  if (perPost(auftrag)) {
    return (
      <p className="text-sm">
        Brief <strong>mit Begleitschreiben</strong> – kommt nach der Freigabe in die <strong>Druckliste</strong>.
        <span className="block text-slate-500">
          Die Rechnung entsteht beim Drucken; Rechnungsdatum ist der Drucktag. Bis zum Versand abbrechbar.
        </span>
      </p>
    )
  }
  return (
    <p className="text-sm">
      Versand <strong>per E-Mail an {auftrag.empfaenger?.email}</strong> am{' '}
      <strong>{termin(auftrag.versandtermin!)}</strong>.
      <span className="block text-slate-500">Bis dahin lässt sich der Versand abbrechen. Rechnungsdatum ist der Versandtag.</span>
    </p>
  )
}

/** Stand der Beauftragung des Instituts und Erfassen der Antwort auf die Anfrage. */
function BeauftragungBereich({ auftrag }: { auftrag: Auftrag }) {
  const [nichtBeauftragt, setNichtBeauftragt] = useState(false)
  const antwort = useBeauftragungAntwort()
  const inst = auftrag.bestattungsinstitut
  if (!inst || auftrag.beauftragung === 'nicht_erfragen') return null
  if (auftrag.beauftragung === 'bestaetigt') {
    return <p className="text-sm text-emerald-800">Beauftragung durch {inst.name} bestätigt.</p>
  }
  return (
    <div className="space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
      <p>
        {auftrag.beauftragung === 'angefragt' ? (
          <>
            Anfrage an <strong>{inst.name}</strong> gesendet – Antwort ausstehend.
          </>
        ) : (
          <>
            Beauftragung durch <strong>{inst.name}</strong> noch nicht bestätigt –{' '}
            {auftrag.anfrage_geplant_fuer ? (
              <>
                die{' '}
                <Link to="/anfragen" className="underline">
                  Anfrage
                </Link>{' '}
                geht {mahnTermin(auftrag.anfrage_geplant_fuer)} automatisch hinaus.
              </>
            ) : (
              <>
                <Link to="/anfragen" className="underline">
                  anfragen
                </Link>
                {auftrag.beauftragung_ab && ` (ab ${datum(auftrag.beauftragung_ab)})`}.
              </>
            )}
          </>
        )}{' '}
        Bis dahin geht keine Rechnung an das Institut.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button className="px-3 py-1.5" disabled={antwort.isPending} onClick={() => antwort.mutate({ auftragId: auftrag.id, bestaetigt: true })}>
          Beauftragung bestätigt
        </Button>
        <Button variante="zweitrangig" className="px-3 py-1.5" onClick={() => setNichtBeauftragt(true)}>
          Nicht beauftragt …
        </Button>
      </div>
      {antwort.isError && <p className="text-red-700">{meldungAus(antwort.error)}</p>}
      <Dialog offen={nichtBeauftragt} titel="Nicht beauftragt" onSchliessen={() => setNichtBeauftragt(false)}>
        {nichtBeauftragt && <NichtBeauftragtFormular auftrag={auftrag} onFertig={() => setNichtBeauftragt(false)} />}
      </Dialog>
    </div>
  )
}

function NichtBeauftragtFormular({ auftrag, onFertig }: { auftrag: Auftrag; onFertig: () => void }) {
  const { data: organisationen = [] } = useOrganisationen()
  const institute = organisationen.filter((o) => o.typ === 'bestattungsinstitut' && o.id !== auftrag.bestattungsinstitut?.id)
  const [ziel, setZiel] = useState<'angehoerige' | 'institut'>('angehoerige')
  const [institutId, setInstitutId] = useState('')
  const [erfragen, setErfragen] = useState(false)
  const [notiz, setNotiz] = useState('')
  const [neuAnlegen, setNeuAnlegen] = useState<string | null>(null)
  const [angelegt, setAngelegt] = useState<Organisation[]>([])
  const antwort = useBeauftragungAntwort()
  const alle = [...institute, ...angelegt]

  function institutWaehlen(id: string, liste = alle) {
    setInstitutId(id)
    setErfragen(!!liste.find((o) => o.id === id)?.beauftragung_erfragen)
  }

  return (
    <div className="mx-auto max-w-xl space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-lg text-sm">
      <h2 className="text-base font-semibold">{auftrag.bestattungsinstitut?.name} wurde nicht beauftragt</h2>
      <label className="flex items-center gap-2">
        <input type="radio" name="ziel" checked={ziel === 'angehoerige'} onChange={() => setZiel('angehoerige')} className="accent-akzent-600" />
        Rechnung an die Angehörigen
      </label>
      <label className="flex items-center gap-2">
        <input type="radio" name="ziel" checked={ziel === 'institut'} onChange={() => setZiel('institut')} className="accent-akzent-600" />
        Ein anderes Institut wurde beauftragt
      </label>
      {ziel === 'institut' && (
        <div className="space-y-3 pl-6">
          <InstitutFeld institute={alle} wert={institutId} onWahl={(id) => institutWaehlen(id)} onNeu={(name) => setNeuAnlegen(name)} />
          {institutId && (
            <Kontrollkaestchen label="Dort ebenfalls erfragen" checked={erfragen} onChange={(e) => setErfragen(e.target.checked)} />
          )}
        </div>
      )}
      <Textbereich label="Notiz (optional)" name="absage_notiz" rows={2} placeholder="z. B. Antwort per Mail: beauftragt ist Peter Paul Lindner" value={notiz} onChange={(e) => setNotiz(e.target.value)} />
      {antwort.isError && <Hinweis art="fehler">{meldungAus(antwort.error)}</Hinweis>}
      <div className="flex justify-end gap-3">
        <Button variante="leise" onClick={onFertig}>
          Abbrechen
        </Button>
        <Button
          disabled={antwort.isPending || (ziel === 'institut' && !institutId)}
          onClick={() =>
            antwort.mutate(
              {
                auftragId: auftrag.id,
                bestaetigt: false,
                neuesInstitutId: ziel === 'institut' ? institutId : undefined,
                dortErfragen: ziel === 'institut' && erfragen,
                notiz: notiz.trim(),
              },
              { onSuccess: onFertig },
            )
          }
        >
          Speichern
        </Button>
      </div>
      <Dialog offen={neuAnlegen !== null} titel="Neues Bestattungsinstitut" onSchliessen={() => setNeuAnlegen(null)}>
        <OrganisationFormular
          titel="Neues Bestattungsinstitut"
          typen={['bestattungsinstitut']}
          vorgaben={{ typ: 'bestattungsinstitut', name: neuAnlegen ?? '' }}
          onFertig={(gespeichert) => {
            setNeuAnlegen(null)
            if (gespeichert) {
              const liste = [...alle, gespeichert]
              setAngelegt((alt) => [...alt, gespeichert])
              institutWaehlen(gespeichert.id, liste)
            }
          }}
        />
      </Dialog>
    </div>
  )
}

/** Fälligkeit und Mahnstand der offenen Rechnung – dieselben Angaben und Aktionen wie in den
 *  offenen Posten, damit ein Fall auch von hier aus weitergeführt werden kann. */
function MahnBereich({ auftrag }: { auftrag: Auftrag }) {
  const p = auftrag.offener_posten
  const [ausbuchenOffen, setAusbuchenOffen] = useState(false)
  const [pauseOffen, setPauseOffen] = useState(false)
  const [umstellenOffen, setUmstellenOffen] = useState(false)
  // Institute werden nicht gemahnt; zahlen sie nicht, geht die Rechnung an die Angehörigen
  const institut = auftrag.empfaenger?.art === 'bestattungsinstitut' ? auftrag.empfaenger.bezeichnung : null
  // An den Nachlass wird nicht gemahnt; nennt das Gericht die Erben, geht die Rechnung neu an sie
  const nachlass = auftrag.empfaenger?.art === 'nachlass' ? auftrag.empfaenger.bezeichnung : null
  const [grund, setGrund] = useState('')
  const freigeben = useMahnungenFreigeben()
  const ausbuchen = useAusbuchen()
  const pause = useMahnpause()
  if (!p && auftrag.mahnschreiben.length === 0) return null

  const m = p?.mahnung
  const stand = m ? mahnStand(m) : null
  const ids = p ? { auftragId: auftrag.id, rechnungId: p.rechnung_id } : null
  const ergebnis = freigeben.data?.[0]
  const fehler = freigeben.error ?? ausbuchen.error ?? pause.error

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 p-4 text-sm">
      {p && m && stand && ids && (
        <>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p>
              {p.tage_ueberfaellig > 0 ? (
                <span className={m.pausiert ? 'font-medium text-slate-600' : 'font-medium text-red-700'}>
                  {p.tage_ueberfaellig} {p.tage_ueberfaellig === 1 ? 'Tag' : 'Tage'} überfällig
                </span>
              ) : (
                <span className="text-slate-600">Zahlung fällig bis {datum(p.faellig_am)}</span>
              )}
              <span className="text-slate-400"> · </span>
              <span className={TON_STIL[stand.ton]}>{stand.text}</span>
            </p>
            {m.laufend && (
              <Link to="/versand" className="text-akzent-700 hover:underline">
                {m.laufend.weg === 'post' ? 'Zur Druckliste' : 'Zum Versand'} →
              </Link>
            )}
          </div>

          {m.faellig && m.naechste && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-amber-50 px-3 py-2">
              <span className="text-amber-900">
                Vorher kurz den Kontoeingang prüfen. {p.empfaenger_email
                  ? 'Die E-Mail geht am nächsten Werktag um 9 Uhr hinaus; ein bis dahin verbuchter Zahlungseingang hält sie an.'
                  : 'Der Brief kommt in die Druckliste.'}
              </span>
              <Button className="px-3 py-1.5" disabled={freigeben.isPending} onClick={() => freigeben.mutate([p.rechnung_id])}>
                {stufeText(m.naechste === 'mahnung' ? 2 : 1)} freigeben
              </Button>
            </div>
          )}
          {ergebnis && <p className={ergebnis.ok ? 'text-emerald-700' : 'text-red-600'}>{ergebnis.meldung}</p>}

          {pauseOffen ? (
            <PauseFormular
              name="mahnpause"
              laeuft={pause.isPending}
              onAbbrechen={() => setPauseOffen(false)}
              onPausieren={(bis, notiz) => pause.mutate({ ...ids, pausiert: true, bis, notiz }, { onSuccess: () => setPauseOffen(false) })}
            />
          ) : ausbuchenOffen ? (
            <div className="flex items-end gap-3">
              <Feld label="Grund" name="ausbuchungsgrund" className="flex-1" placeholder="z. B. Nachlass überschuldet" value={grund} onChange={(e) => setGrund(e.target.value)} />
              <Button
                variante="gefahr"
                disabled={!grund.trim() || ausbuchen.isPending}
                onClick={() => ausbuchen.mutate({ ...ids, grund }, { onSuccess: () => setAusbuchenOffen(false) })}
              >
                Ausbuchen
              </Button>
              <Button variante="leise" onClick={() => setAusbuchenOffen(false)}>
                Abbrechen
              </Button>
            </div>
          ) : (
            <div className="flex flex-wrap gap-4 text-xs">
              <button
                className="text-slate-600 hover:text-slate-900 hover:underline"
                disabled={pause.isPending}
                onClick={() => (m.pausiert ? pause.mutate({ ...ids, pausiert: false }) : setPauseOffen(true))}
              >
                {m.pausiert ? 'Mahnen wieder aufnehmen' : 'Mahnen pausieren'}
              </button>
              {p.tage_ueberfaellig > 0 && (
                <button className="text-slate-600 hover:text-rose-800 hover:underline" onClick={() => setAusbuchenOffen(true)}>
                  Ausbuchen (uneinbringlich) …
                </button>
              )}
              {institut && p.tage_ueberfaellig > 0 && (
                <button className="text-slate-600 hover:text-slate-900 hover:underline" onClick={() => setUmstellenOffen(true)}>
                  An Angehörige umstellen …
                </button>
              )}
              {nachlass && (
                <button className="text-slate-600 hover:text-slate-900 hover:underline" onClick={() => setUmstellenOffen(true)}>
                  An die Erben umstellen …
                </button>
              )}
            </div>
          )}
        </>
      )}

      {(institut ?? nachlass) && p && (
        <UmstellenDialog
          offen={umstellenOffen}
          auftragId={auftrag.id}
          institut={institut ?? nachlass ?? ''}
          nachlass={!!nachlass}
          onSchliessen={() => setUmstellenOffen(false)}
        />
      )}

      {auftrag.mahnschreiben.length > 0 && (
        <ul className="space-y-1 border-t border-slate-100 pt-3">
          {auftrag.mahnschreiben.map((s) => (
            <li key={s.versand_id} className="flex flex-wrap justify-between gap-2">
              <span>
                {stufeText(s.stufe === 'mahnung' ? 2 : 1)}
                <span className="text-slate-500">
                  {' '}
                  · {s.am ? `versendet am ${datum(s.am)}` : s.weg === 'email' ? `geplant für ${mahnTermin(s.geplant_fuer)}` : 'noch nicht gedruckt'} ·{' '}
                  {s.weg === 'email' ? 'E-Mail' : 'Post'}
                  {s.frist && ` · Frist ${datum(s.frist)}`}
                </span>
              </span>
              <a href={`/api/versand/${s.versand_id}/pdf`} target="_blank" rel="noreferrer" className="text-akzent-700 hover:underline">
                PDF
              </a>
            </li>
          ))}
        </ul>
      )}
      {fehler && <p className="text-red-600">{meldungAus(fehler)}</p>}
    </div>
  )
}

function RechnungsBereich({ auftrag }: { auftrag: Auftrag }) {
  const rechnungen = [...auftrag.rechnungen].reverse()
  // Während ein Versand geplant ist, gibt es nur „abbrechen“ – kein Bezahlen oder Stornieren.
  const aktionenErlaubt = auftrag.status !== 'freigegeben'
  // Rechnung ans Institut erst nach bestätigter Beauftragung (Hinweis steht im BeauftragungBereich)
  const beauftragungOffen =
    (auftrag.beauftragung === 'offen' || auftrag.beauftragung === 'angefragt') &&
    auftrag.empfaenger?.art === 'bestattungsinstitut'
  return (
    <Karte titel="Rechnung">
      <div className="space-y-6">
        <BeauftragungBereich auftrag={auftrag} />
        {auftrag.status === 'erfasst' && <InstitutErmitteln auftrag={auftrag} />}
        <VersandStand auftrag={auftrag} />
        <MahnBereich auftrag={auftrag} />
        {auftrag.status === 'erfasst' && !beauftragungOffen && <RechnungErstellen auftrag={auftrag} />}
        {auftrag.status === 'abgerechnet' && !beauftragungOffen && <FreigabeKnopf auftrag={auftrag} />}
        {rechnungen.length > 0 && (
          <ul className="space-y-3">
            {rechnungen.map((r) => (
              <RechnungEintrag key={r.id} auftragId={auftrag.id} rechnung={r} aktionenErlaubt={aktionenErlaubt} />
            ))}
          </ul>
        )}
      </div>
    </Karte>
  )
}

function VersandStand({ auftrag }: { auftrag: Auftrag }) {
  const aktion = useVersandAktion()
  const v = auftrag.versand
  // Selbst verschickt (kein eigener Versandeintrag) – auch wenn es für eine stornierte Vorgängerin
  // einen gibt, gilt die aktuelle Rechnung
  const r = auftrag.rechnungen.find((x) => x.status !== 'storniert')
  if (r?.versendet_am && v?.rechnungsnummer !== r.nummer) {
    return (
      <Hinweis art="erfolg">
        {r.nummer} versendet {r.versandweg === 'post' ? 'per Post' : 'per E-Mail'} am {datumBerlin(r.versendet_am)}.
      </Hinweis>
    )
  }
  if (!v) return null
  const weg = v.weg === 'email' ? `per E-Mail an ${v.empfaenger_email}` : 'per Post'
  if (v.status === 'gesendet') {
    return (
      <Hinweis art="erfolg">
        Versendet {weg} am {termin(v.gesendet_am!)}.{' '}
        <a href={`/api/versand/${v.id}/pdf`} target="_blank" rel="noreferrer" className="font-medium underline">
          Versendetes PDF
        </a>
      </Hinweis>
    )
  }
  if (v.status === 'fehlgeschlagen' || v.status === 'unklar') {
    return (
      <Hinweis art="fehler">
        Versand {v.status === 'unklar' ? 'unterbrochen – Ausgang unklar' : 'fehlgeschlagen'}: {v.letzter_fehler}{' '}
        <Link to="/versand" className="font-medium underline">
          Zum Versand
        </Link>
      </Hinweis>
    )
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">
      <span>
        {v.weg === 'post' ? (
          <>
            {v.rechnungsnummer} liegt in der <Link to="/versand" className="font-medium underline">Druckliste</Link>
            {v.gedruckt_am ? ' – gedruckt, aber noch nicht als versendet erfasst.' : '.'}{' '}
            <a href={`/api/versand/${v.id}/pdf`} target="_blank" rel="noreferrer" className="font-medium underline">
              Brief ansehen
            </a>
          </>
        ) : (
          <>
            {v.rechnungsnummer}: {v.status === 'in_arbeit' ? 'wird gerade versendet' : `Versand geplant für ${termin(v.geplant_fuer)}`}{' '}
            {weg}.
          </>
        )}
      </span>
      {v.status === 'geplant' && (
        <Button variante="gefahr" className="px-3 py-1" disabled={aktion.isPending} onClick={() => aktion.mutate({ versandId: v.id, aktion: 'abbrechen' })}>
          Versand abbrechen
        </Button>
      )}
      {aktion.isError && <p className="w-full text-red-700">{meldungAus(aktion.error)}</p>}
    </div>
  )
}

/** Eine schon (von Hand) erstellte Rechnung nachträglich versenden. */
function FreigabeKnopf({ auftrag }: { auftrag: Auftrag }) {
  const freigeben = useAuftragFreigeben()
  const [selbst, setSelbst] = useState(false)
  const rechnung = auftrag.rechnungen.find((r) => r.status === 'offen')
  if (!auftrag.versandtermin || !auftrag.empfaenger) return null
  if (selbst && rechnung) {
    return (
      <SelbstVerschicktFormular
        auftragId={auftrag.id}
        nummer={rechnung.nummer}
        rechnungsdatum={rechnung.rechnungsdatum}
        perPost={perPost(auftrag)}
        onFertig={() => setSelbst(false)}
      />
    )
  }
  return (
    <div className="space-y-2">
      <FreigabeText auftrag={auftrag} />
      <div className="flex flex-wrap gap-3">
        <Button disabled={freigeben.isPending} onClick={() => freigeben.mutate({ auftragId: auftrag.id, sofort: false })}>
          Rechnung freigeben
        </Button>
        {!perPost(auftrag) && (
          <Button variante="zweitrangig" disabled={freigeben.isPending} onClick={() => freigeben.mutate({ auftragId: auftrag.id, sofort: true })}>
            Sofort senden
          </Button>
        )}
        {rechnung && (
          <Button variante="leise" disabled={freigeben.isPending} onClick={() => setSelbst(true)}>
            Selbst verschickt …
          </Button>
        )}
      </div>
      {freigeben.isError && <Hinweis art="fehler">{meldungAus(freigeben.error)}</Hinweis>}
    </div>
  )
}

function RechnungErstellen({ auftrag }: { auftrag: Auftrag }) {
  const [rechnungsdatum, setRechnungsdatum] = useState(heuteIso())
  const [abweichend, setAbweichend] = useState(false)
  const [fahrtkosten, setFahrtkosten] = useState('')
  const fahrtkostenWert = abweichend && fahrtkosten ? fahrtkosten.replace(',', '.') : undefined
  const vorschau = useRechnungsvorschau(auftrag.id, fahrtkostenWert, true)
  const erstellen = useRechnungErstellen()
  const freigeben = useAuftragFreigeben()
  const [nurErstellen, setNurErstellen] = useState(false)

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

      {!nurErstellen && auftrag.versandtermin && (
        <div className="space-y-3 rounded-lg border border-akzent-50 bg-akzent-50/40 p-4">
          <FreigabeText auftrag={auftrag} />
          {freigeben.isError && <Hinweis art="fehler">{meldungAus(freigeben.error, 'Freigabe fehlgeschlagen')}</Hinweis>}
          <div className="flex flex-wrap items-center gap-3">
            <Button disabled={freigeben.isPending || vorschau.isFetching} onClick={() => freigeben.mutate({ auftragId: auftrag.id, sofort: false })}>
              Rechnung über {euro(v.summe)} freigeben
            </Button>
            {!perPost(auftrag) && (
              <Button variante="zweitrangig" disabled={freigeben.isPending} onClick={() => freigeben.mutate({ auftragId: auftrag.id, sofort: true })}>
                Sofort senden
              </Button>
            )}
            <a href={`/api/auftraege/${auftrag.id}/rechnungsvorschau.pdf`} target="_blank" rel="noreferrer" className="text-sm text-akzent-700 hover:underline">
              {perPost(auftrag) ? 'Brief-Vorschau' : 'PDF-Vorschau'}
            </a>
          </div>
          <button className="text-sm text-slate-500 hover:underline" onClick={() => setNurErstellen(true)}>
            Ohne Versand nur erstellen, z. B. für anteilige Fahrtkosten …
          </button>
        </div>
      )}

      {(nurErstellen || !auftrag.versandtermin) && (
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

      )}

      {(nurErstellen || !auftrag.versandtermin) && (
        <>
          {erstellen.isError && <Hinweis art="fehler">{meldungAus(erstellen.error, 'Rechnung konnte nicht erstellt werden')}</Hinweis>}
          <div className="flex items-center gap-3">
            <Button
              variante="zweitrangig"
              disabled={erstellen.isPending || vorschau.isFetching}
              onClick={() => erstellen.mutate({ auftragId: auftrag.id, rechnungsdatum, fahrtkosten: fahrtkostenWert })}
            >
              {erstellen.isPending ? 'Erstelle …' : `Rechnung über ${euro(v.summe)} erstellen (ohne Versand)`}
            </Button>
            {auftrag.versandtermin && (
              <button className="text-sm text-slate-500 hover:underline" onClick={() => setNurErstellen(false)}>
                zurück zur Freigabe
              </button>
            )}
          </div>
        </>
      )}
    </div>
  )
}

const RECHNUNG_STATUS = {
  offen: 'bg-amber-100 text-amber-800',
  bezahlt: 'bg-emerald-100 text-emerald-800',
  storniert: 'bg-slate-100 text-slate-500 line-through',
  ausgebucht: 'bg-rose-100 text-rose-800',
}

function RechnungEintrag({
  auftragId,
  rechnung: r,
  aktionenErlaubt,
}: {
  auftragId: string
  rechnung: Rechnung
  aktionenErlaubt: boolean
}) {
  const [modus, setModus] = useState<'storno' | null>(null)
  const [zahlen, setZahlen] = useState(false)
  const [grund, setGrund] = useState('')
  const storno = useRechnungStornieren()
  const fehler = storno.error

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
            {r.ausbuchungsgrund && ` · ausgebucht am ${datum(r.ausgebucht_am)}: ${r.ausbuchungsgrund}`}
            {r.mahnpause && r.status === 'offen' && ' · Mahnen pausiert'}
          </p>
          {r.zahlungen.map((z) => (
            <p key={z.id} className="text-sm text-emerald-800">
              Zahlungseingang {euro(z.betrag)} am {datum(z.eingang_am)}
              {z.zahler && ` · ${z.zahler}`}
              {z.rechnungsnummern.length > 1 && ` · Sammelzahlung mit ${z.rechnungsnummern.filter((n) => n !== r.nummer).join(', ')}`}
              {z.buchung === 'gebucht' && <span className="text-slate-500"> · in Actual gebucht</span>}
              {z.buchung === 'ausstehend' && <span className="text-slate-500"> · Buchung in Actual läuft</span>}
              {z.buchung === 'fehlgeschlagen' && (
                <span className="block text-red-700">Buchung in Actual fehlgeschlagen: {z.buchung_fehler}</span>
              )}
            </p>
          ))}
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
          {r.status === 'ausgebucht' && !modus && (
            <Button className="px-3 py-1.5" onClick={() => setZahlen(true)}>
              Doch bezahlt
            </Button>
          )}
          {r.status === 'offen' && aktionenErlaubt && !modus && (
            <>
              <Button className="px-3 py-1.5" onClick={() => setZahlen(true)}>
                Bezahlt
              </Button>
              <Button variante="gefahr" className="px-3 py-1.5" onClick={() => setModus('storno')}>
                Stornieren
              </Button>
            </>
          )}
        </div>
      </div>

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
      <ZahlungDialog rechnungen={zahlen ? [{ id: r.id, nummer: r.nummer, summe: r.summe }] : []} onSchliessen={() => setZahlen(false)} />
    </li>
  )
}
