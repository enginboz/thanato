import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import type { Auftrag, AuftragEingabe, Geschlecht, Organisation } from '../api/client'
import { useAuftrag, useAuftragSpeichern, useNaechsteNummer, useOrganisationen } from '../api/hooks'
import { AdressBlock, AdressWarnung } from '../components/AdressBlock'
import { Dialog } from '../components/Dialog'
import { InstitutFeld } from '../components/InstitutFeld'
import { OrganisationFormular } from '../components/OrganisationFormular'
import { StellenSuche } from '../components/StellenSuche'
import { StrassenFeld } from '../components/StrassenFeld'
import { Auswahl, Button, Feld, Hinweis, Karte, Kontrollkaestchen, Laedt, Seitenkopf, Textbereich } from '../components/ui'
import { gleich, useAdressBestaetigung, vollstaendig, type AdressFelder } from '../lib/adressen'
import { automatischerEmpfaenger, name, nimmtRechnungenAn } from '../lib/empfaenger'
import { meldungAus, useFeldfehler } from '../lib/fehler'
import { heuteIso } from '../lib/format'
import { ORGANISATION_TYP, kontaktText } from '../lib/organisation'

// --- Formularzustand: alles als Text, Umwandlung erst beim Absenden -------------------------

const ADRESSE = { strasse: '', hausnummer: '', plz: '', ort: '' }
type Adresse = typeof ADRESSE

type AngehoerigerFormular = Adresse & {
  id?: string
  anrede: '' | 'frau' | 'herr'
  vorname: string
  nachname: string
  verwandtschaft: string
  telefon: string
  email: string
}

type Formular = {
  nummer: string
  datum: string
  uhrzeit: string
  besondere_umstaende: boolean
  bemerkung: string
  verstorbene: { nachname: string; vorname: string; geburtsdatum: string; geschlecht: Geschlecht }
  einsatzort: Adresse
  meldeadresse_art: Auftrag['meldeadresse_art']
  meldeadresse: Adresse
  fahrstrecke_km: string
  bestattungsinstitut_id: string
  /** Vor der Rechnung beim Institut erfragen, ob es beauftragt wurde */
  beauftragung_erfragen: boolean
  angehoerige: AngehoerigerFormular[]
  /** IDs der beteiligten Behörden und Betreuungen */
  beteiligte: string[]
  /** 'automatisch' | 'bestattungsinstitut' | 'a:<index>' (Angehörige) | 'b:<id>' (beteiligte Stelle)
   *  | 'n:<id>' (Nachlass, zugestellt über das Nachlassgericht – eine beteiligte Behörde) */
  empfaenger: string
}

const NEUER_ANGEHOERIGER: AngehoerigerFormular = {
  ...ADRESSE,
  anrede: '',
  vorname: '',
  nachname: '',
  verwandtschaft: '',
  telefon: '',
  email: '',
}

function jetzt(): string {
  return new Date().toTimeString().slice(0, 5)
}

function leeresFormular(): Formular {
  return {
    nummer: '',
    datum: heuteIso(),
    uhrzeit: jetzt(),
    besondere_umstaende: false,
    bemerkung: '',
    verstorbene: { nachname: '', vorname: '', geburtsdatum: '', geschlecht: 'unbekannt' },
    einsatzort: { ...ADRESSE },
    meldeadresse_art: 'wie_einsatzort',
    meldeadresse: { ...ADRESSE },
    fahrstrecke_km: '',
    bestattungsinstitut_id: '',
    beauftragung_erfragen: false,
    angehoerige: [],
    beteiligte: [],
    empfaenger: 'automatisch',
  }
}

const text = (v: string | null | undefined) => v ?? ''

function ausAuftrag(a: Auftrag): Formular {
  const empfIndex = a.angehoerige.findIndex((x) => x.ist_rechnungsempfaenger)
  return {
    nummer: String(a.nummer),
    datum: a.datum,
    uhrzeit: a.uhrzeit.slice(0, 5),
    besondere_umstaende: a.besondere_umstaende,
    bemerkung: text(a.bemerkung),
    verstorbene: { ...a.verstorbene },
    einsatzort: { ...a.einsatzort },
    meldeadresse_art: a.meldeadresse_art,
    meldeadresse: a.meldeadresse_art === 'abweichend' && a.meldeadresse ? { ...a.meldeadresse } : { ...ADRESSE },
    fahrstrecke_km: a.fahrstrecke_km == null ? '' : String(a.fahrstrecke_km),
    bestattungsinstitut_id: a.bestattungsinstitut?.id ?? '',
    beauftragung_erfragen: a.beauftragung !== 'nicht_erfragen',
    angehoerige: a.angehoerige.map((x) => ({
      id: x.id,
      anrede: x.anrede ?? '',
      vorname: text(x.vorname),
      nachname: x.nachname,
      verwandtschaft: text(x.verwandtschaft),
      telefon: text(x.telefon),
      email: text(x.email),
      strasse: text(x.strasse),
      hausnummer: text(x.hausnummer),
      plz: text(x.plz),
      ort: text(x.ort),
    })),
    beteiligte: a.beteiligte.map((o) => o.id),
    empfaenger:
      a.empfaenger_wahl === 'angehoeriger' && empfIndex >= 0
        ? `a:${empfIndex}`
        : a.empfaenger_wahl === 'behoerde' && a.empfaenger_behoerde_id
          ? `b:${a.empfaenger_behoerde_id}`
          : a.empfaenger_wahl === 'nachlass' && a.empfaenger_behoerde_id
            ? `n:${a.empfaenger_behoerde_id}`
          : a.empfaenger_wahl === 'bestattungsinstitut' && nimmtRechnungenAn(a.bestattungsinstitut ?? undefined)
            ? 'bestattungsinstitut'
            : 'automatisch',
  }
}

const leerZuNull = (v: string) => (v.trim() === '' ? null : v.trim())

function zuEingabe(f: Formular): AuftragEingabe {
  const [art, wert] = f.empfaenger.split(':')
  return {
    nummer: f.nummer ? Number(f.nummer) : null,
    datum: f.datum,
    uhrzeit: f.uhrzeit,
    besondere_umstaende: f.besondere_umstaende,
    bemerkung: leerZuNull(f.bemerkung),
    verstorbene: f.verstorbene,
    einsatzort: f.einsatzort,
    meldeadresse_art: f.meldeadresse_art,
    meldeadresse: f.meldeadresse_art === 'abweichend' ? f.meldeadresse : null,
    fahrstrecke_km: f.fahrstrecke_km === '' ? null : Number(f.fahrstrecke_km),
    bestattungsinstitut_id: f.bestattungsinstitut_id || null,
    angehoerige: f.angehoerige.map((x) => ({
      id: x.id ?? null,
      anrede: x.anrede || null,
      vorname: leerZuNull(x.vorname),
      nachname: x.nachname,
      verwandtschaft: leerZuNull(x.verwandtschaft),
      telefon: leerZuNull(x.telefon),
      email: leerZuNull(x.email),
      strasse: leerZuNull(x.strasse),
      hausnummer: leerZuNull(x.hausnummer),
      plz: leerZuNull(x.plz),
      ort: leerZuNull(x.ort),
    })),
    beteiligte: f.beteiligte,
    beauftragung_erfragen: !!f.bestattungsinstitut_id && f.beauftragung_erfragen,
    empfaenger:
      art === 'a'
        ? { art: 'angehoeriger', index: Number(wert) }
        : art === 'b'
          ? { art: 'behoerde', organisation_id: wert }
          : art === 'n'
            ? { art: 'nachlass', organisation_id: wert }
          : art === 'bestattungsinstitut'
            ? { art: 'bestattungsinstitut' }
            : { art: 'automatisch' },
  }
}

// --- Seite ---------------------------------------------------------------------------------

export function AuftragFormularSeite() {
  const { id } = useParams()
  const { data: auftrag, isLoading } = useAuftrag(id)
  if (id && (isLoading || !auftrag)) return <Laedt />
  return <AuftragFormular key={id ?? 'neu'} auftrag={auftrag} />
}

function AuftragFormular({ auftrag }: { auftrag?: Auftrag }) {
  const navigate = useNavigate()
  const speichern = useAuftragSpeichern()
  const { data: naechsteNummer } = useNaechsteNummer(!auftrag)
  const { data: organisationen = [] } = useOrganisationen()
  const [f, setF] = useState<Formular>(() => (auftrag ? ausAuftrag(auftrag) : leeresFormular()))
  const bestaetigung = useAdressBestaetigung()

  const { fehler, gesamt, bearbeitet } = useFeldfehler(speichern.error)
  const institute = organisationen.filter((o) => o.typ === 'bestattungsinstitut')
  const [neuesInstitut, setNeuesInstitut] = useState<string | null>(null)
  const [neueStelle, setNeueStelle] = useState<string | null>(null)
  // Bekannte Stellen: aktive aus der Liste, dazu die schon beteiligten (auch deaktivierte) und
  // die eben angelegten, bis die Liste neu geladen ist.
  const [angelegt, setAngelegt] = useState<Organisation[]>([])
  const stellen = new Map<string, Organisation>()
  for (const o of [...(auftrag?.beteiligte ?? []), ...angelegt, ...organisationen]) {
    if (o.typ !== 'bestattungsinstitut') stellen.set(o.id, o)
  }
  const beteiligte = f.beteiligte.flatMap((id) => stellen.get(id) ?? [])

  function stelleHinzufuegen(o: Organisation) {
    setF((alt) => (alt.beteiligte.includes(o.id) ? alt : { ...alt, beteiligte: [...alt.beteiligte, o.id] }))
  }

  /** War die Stelle Rechnungsempfänger, fällt der Empfänger auf „Automatisch“ zurück. */
  function stelleEntfernen(id: string) {
    setF((alt) => ({
      ...alt,
      beteiligte: alt.beteiligte.filter((x) => x !== id),
      empfaenger: alt.empfaenger === `b:${id}` || alt.empfaenger === `n:${id}` ? 'automatisch' : alt.empfaenger,
    }))
  }

  /** Institut wechseln. War „das Institut“ Empfänger und nimmt das neue keine Rechnungen an
   *  (oder es ist keins mehr zugeordnet), fällt der Empfänger auf „Automatisch“ zurück. */
  function institutSetzen(id: string, liste = institute) {
    const inst = liste.find((o) => o.id === id)
    bestaetigung.zuruecksetzen()
    setF((alt) => ({
      ...alt,
      bestattungsinstitut_id: id,
      // Wechsel des Instituts: Vorgabe des neuen Instituts übernehmen
      beauftragung_erfragen: id === alt.bestattungsinstitut_id ? alt.beauftragung_erfragen : !!inst?.beauftragung_erfragen,
      empfaenger: alt.empfaenger === 'bestattungsinstitut' && !nimmtRechnungenAn(inst) ? 'automatisch' : alt.empfaenger,
    }))
  }

  // Kleine Helfer, damit die Felder unten lesbar bleiben
  const setze = <K extends keyof Formular>(k: K, v: Formular[K]) => {
    bestaetigung.zuruecksetzen()
    setF((alt) => ({ ...alt, [k]: v }))
  }
  const feld = (pfad: string, wert: string, aendern: (v: string) => void) => ({
    name: pfad,
    value: wert,
    fehler: fehler[pfad],
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
      bearbeitet(pfad)
      aendern(e.target.value)
    },
  })
  const verst = (k: keyof Formular['verstorbene']) =>
    feld(`verstorbene.${k}`, f.verstorbene[k], (v) => setze('verstorbene', { ...f.verstorbene, [k]: v }))
  const ort = (k: keyof Adresse) =>
    feld(`einsatzort.${k}`, f.einsatzort[k], (v) => setze('einsatzort', { ...f.einsatzort, [k]: v }))
  const melde = (k: keyof Adresse) =>
    feld(`meldeadresse.${k}`, f.meldeadresse[k], (v) => setze('meldeadresse', { ...f.meldeadresse, [k]: v }))
  /** Übernimmt eine komplette Adresse (Vorschlag) und entfernt deren Feldfehler. */
  const adresseUebernehmen = (pfad: string, a: AdressFelder) => {
    for (const k of ['strasse', 'hausnummer', 'plz', 'ort']) bearbeitet(`${pfad}.${k}`)
    if (pfad === 'einsatzort' || pfad === 'meldeadresse') setze(pfad, a)
    else {
      const i = Number(pfad.split('.')[1])
      setze('angehoerige', f.angehoerige.map((x, j) => (j === i ? { ...x, ...a } : x)))
    }
  }
  const meldeadresseAnders =
    f.meldeadresse_art === 'abweichend' && vollstaendig(f.meldeadresse) && !gleich(f.meldeadresse, f.einsatzort)
  const ang = (i: number, k: keyof AngehoerigerFormular) =>
    feld(`angehoerige.${i}.${k}`, f.angehoerige[i][k] ?? '', (v) =>
      setze('angehoerige', f.angehoerige.map((x, j) => (j === i ? { ...x, [k]: v } : x))),
    )

  function angehoerigenEntfernen(i: number) {
    const [art, wert] = f.empfaenger.split(':')
    let empfaenger = f.empfaenger
    if (art === 'a') {
      const idx = Number(wert)
      empfaenger = idx === i ? 'automatisch' : idx > i ? `a:${idx - 1}` : f.empfaenger
    }
    bestaetigung.zuruecksetzen()
    setF({ ...f, angehoerige: f.angehoerige.filter((_, j) => j !== i), empfaenger })
  }

  async function absenden(e: FormEvent) {
    e.preventDefault()
    const adressen = [
      { name: 'Einsatzort', adresse: f.einsatzort },
      ...(f.meldeadresse_art === 'abweichend' ? [{ name: 'Meldeadresse', adresse: f.meldeadresse }] : []),
      ...f.angehoerige.map((a, i) => ({
        name: [a.vorname, a.nachname].filter(Boolean).join(' ') || `Angehörige ${i + 1}`,
        adresse: a,
      })),
    ]
    if (!(await bestaetigung.darfSpeichern(adressen))) return
    speichern.mutate(
      { id: auftrag?.id, eingabe: zuEingabe(f) },
      { onSuccess: (gespeichert) => navigate(`/auftraege/${gespeichert.id}`) },
    )
  }

  const allgemeinerFehler =
    speichern.isError && gesamt === 0 ? meldungAus(speichern.error, 'Speichern fehlgeschlagen') : null

  return (
    <form onSubmit={absenden} className="space-y-6" noValidate>
      <Seitenkopf
        titel={auftrag ? `Auftrag ${auftrag.nummer} bearbeiten` : 'Neuer Auftrag'}
        unterzeile={auftrag && auftrag.rechnungen.length > 0 ? 'Bereits erstellte Rechnungen bleiben unverändert.' : undefined}
      />
      {auftrag?.status === 'freigegeben' && (
        <Hinweis art="info">
          Der Versand dieser Rechnung ist schon geplant. Änderungen hier fließen nicht mehr in Rechnung oder Mail ein – dafür
          den Versand abbrechen und neu freigeben.
        </Hinweis>
      )}
      {allgemeinerFehler && <Hinweis art="fehler">{allgemeinerFehler}</Hinweis>}
      {Object.keys(fehler).length > 0 && <Hinweis art="fehler">Bitte die markierten Felder prüfen.</Hinweis>}

      <Karte titel="Einsatz">
        <div className="grid gap-4 sm:grid-cols-6">
          <Feld
            label="Auftragsnummer"
            type="number"
            min={1}
            className="sm:col-span-2"
            placeholder={naechsteNummer ? String(naechsteNummer) : undefined}
            hinweis={auftrag ? undefined : 'Leer lassen für die nächste freie Nummer'}
            {...feld('nummer', f.nummer, (v) => setze('nummer', v))}
          />
          <Feld label="Datum" type="date" required className="sm:col-span-2" {...feld('datum', f.datum, (v) => setze('datum', v))} />
          <Feld label="Uhrzeit" type="time" required className="sm:col-span-2" {...feld('uhrzeit', f.uhrzeit, (v) => setze('uhrzeit', v))} />
          <div className="sm:col-span-6">
            <Kontrollkaestchen
              label="Besondere Todesumstände (GOÄ-Nr. 102)"
              hinweis="z. B. unbekannte Identität, nicht natürlicher Tod, fortgeschrittene Leichenveränderung"
              checked={f.besondere_umstaende}
              onChange={(e) => setze('besondere_umstaende', e.target.checked)}
            />
          </div>
        </div>
      </Karte>

      <Karte titel="Verstorbene Person">
        <div className="grid gap-4 sm:grid-cols-6">
          <Feld label="Nachname" required className="sm:col-span-3" {...verst('nachname')} />
          <Feld label="Vorname" required className="sm:col-span-3" {...verst('vorname')} />
          <Feld label="Geburtsdatum" type="date" required className="sm:col-span-3" {...verst('geburtsdatum')} />
          <Auswahl label="Geschlecht" className="sm:col-span-3" {...verst('geschlecht')}>
            <option value="weiblich">weiblich</option>
            <option value="maennlich">männlich</option>
            <option value="divers">divers</option>
            <option value="unbekannt">unbekannt</option>
          </Auswahl>
        </div>
      </Karte>

      <Karte titel="Einsatzort" beschreibung="Von der Praxisadresse aus wird die Fahrstrecke berechnet.">
        <div className="grid gap-4 sm:grid-cols-6">
          <AdressBlock adresse={f.einsatzort} onVorschlag={(v) => setze('einsatzort', v)}>
            <StrassenFeld label="Straße" required className="sm:col-span-4" {...ort('strasse')} onAuswahl={(a) => adresseUebernehmen('einsatzort', a)} />
            <Feld label="Hausnummer" required className="sm:col-span-2" {...ort('hausnummer')} />
            <Feld label="PLZ" required inputMode="numeric" className="sm:col-span-2" {...ort('plz')} />
            <Feld label="Ort" required className="sm:col-span-4" {...ort('ort')} />
          </AdressBlock>
          <Feld
            label="Fahrstrecke (km)"
            type="number"
            min={0}
            className="sm:col-span-2"
            hinweis="Leer lassen = automatisch berechnen"
            {...feld('fahrstrecke_km', f.fahrstrecke_km, (v) => setze('fahrstrecke_km', v))}
          />
          <div className="space-y-3 border-t border-slate-100 pt-4 sm:col-span-6">
            <Kontrollkaestchen
              label="Meldeadresse der verstorbenen Person ist der Einsatzort"
              checked={f.meldeadresse_art === 'wie_einsatzort'}
              onChange={(e) => setze('meldeadresse_art', e.target.checked ? 'wie_einsatzort' : 'abweichend')}
            />
            {f.meldeadresse_art !== 'wie_einsatzort' && (
              <Kontrollkaestchen
                label="Meldeadresse unbekannt"
                hinweis="z. B. unbekannte Identität oder ohne festen Wohnsitz"
                checked={f.meldeadresse_art === 'unbekannt'}
                onChange={(e) => setze('meldeadresse_art', e.target.checked ? 'unbekannt' : 'abweichend')}
              />
            )}
          </div>
          {f.meldeadresse_art === 'abweichend' && (
            <AdressBlock adresse={f.meldeadresse} onVorschlag={(v) => setze('meldeadresse', v)}>
              <p className="text-sm font-semibold text-slate-700 sm:col-span-6">Meldeadresse</p>
              <StrassenFeld label="Straße" required className="sm:col-span-4" {...melde('strasse')} onAuswahl={(a) => adresseUebernehmen('meldeadresse', a)} />
              <Feld label="Hausnummer" required className="sm:col-span-2" {...melde('hausnummer')} />
              <Feld label="PLZ" required inputMode="numeric" className="sm:col-span-2" {...melde('plz')} />
              <Feld label="Ort" required className="sm:col-span-4" {...melde('ort')} />
            </AdressBlock>
          )}
        </div>
      </Karte>

      <Karte titel="Bestattungsinstitut">
        <InstitutFeld
          institute={institute}
          wert={f.bestattungsinstitut_id}
          onWahl={(id) => institutSetzen(id)}
          onNeu={(name) => setNeuesInstitut(name)}
        />
        {f.bestattungsinstitut_id && (
          <div className="mt-4">
            <Kontrollkaestchen
              label="Beauftragung beim Institut erfragen"
              hinweis="Die Rechnung geht erst an das Institut, wenn es die Beauftragung bestätigt hat (Anfragen)."
              checked={f.beauftragung_erfragen}
              onChange={(e) => setze('beauftragung_erfragen', e.target.checked)}
            />
          </div>
        )}
      </Karte>
      <Dialog offen={neuesInstitut !== null} titel="Neues Bestattungsinstitut" onSchliessen={() => setNeuesInstitut(null)}>
        <OrganisationFormular
          titel="Neues Bestattungsinstitut"
          typen={['bestattungsinstitut']}
          vorgaben={{ typ: 'bestattungsinstitut', name: neuesInstitut ?? '' }}
          onFertig={(gespeichert) => {
            setNeuesInstitut(null)
            if (gespeichert) institutSetzen(gespeichert.id, [...institute, gespeichert])
          }}
        />
      </Dialog>

      <Karte
        titel="Angehörige"
        aktion={
          <Button variante="zweitrangig" onClick={() => setze('angehoerige', [...f.angehoerige, { ...NEUER_ANGEHOERIGER }])}>
            Angehörige hinzufügen
          </Button>
        }
      >
        {f.angehoerige.length === 0 ? (
          <p className="text-sm text-slate-500">Keine Angehörigen erfasst.</p>
        ) : (
          <div className="space-y-6">
            {f.angehoerige.map((_, i) => (
              <fieldset key={i} className="rounded-lg border border-slate-200 p-4">
                <div className="mb-3 flex items-center justify-between">
                  <legend className="text-sm font-medium text-slate-700">Angehörige {i + 1}</legend>
                  <div className="flex gap-1">
                    <Button
                      variante="leise"
                      className="px-2 py-1 text-xs"
                      onClick={() => setze('angehoerige', f.angehoerige.map((x, j) => (j === i ? { ...x, ...f.einsatzort } : x)))}
                    >
                      Adresse wie Einsatzort
                    </Button>
                    {meldeadresseAnders && (
                      <Button
                        variante="leise"
                        className="px-2 py-1 text-xs"
                        onClick={() => setze('angehoerige', f.angehoerige.map((x, j) => (j === i ? { ...x, ...f.meldeadresse } : x)))}
                      >
                        Adresse wie Meldeadresse
                      </Button>
                    )}
                    <Button variante="leise" className="px-2 py-1 text-xs text-red-700" onClick={() => angehoerigenEntfernen(i)}>
                      Entfernen
                    </Button>
                  </div>
                </div>
                {fehler[`angehoerige.${i}`] && <p className="mb-3 text-sm text-red-600">{fehler[`angehoerige.${i}`]}</p>}
                <div className="grid gap-4 sm:grid-cols-6">
                  <Auswahl label="Anrede" className="sm:col-span-1" hinweis="für Mail und Brief" {...ang(i, 'anrede')}>
                    <option value="">–</option>
                    <option value="frau">Frau</option>
                    <option value="herr">Herr</option>
                  </Auswahl>
                  <Feld label="Vorname" className="sm:col-span-2" {...ang(i, 'vorname')} />
                  <Feld label="Nachname" required className="sm:col-span-2" {...ang(i, 'nachname')} />
                  <Feld label="Verwandtschaft" className="sm:col-span-1" {...ang(i, 'verwandtschaft')} />
                  <Feld label="Telefon" type="tel" className="sm:col-span-3" {...ang(i, 'telefon')} />
                  <Feld label="E-Mail" type="email" className="sm:col-span-3" {...ang(i, 'email')} />
                  <AdressBlock
                    adresse={f.angehoerige[i]}
                    onVorschlag={(v) => setze('angehoerige', f.angehoerige.map((x, j) => (j === i ? { ...x, ...v } : x)))}
                  >
                    <StrassenFeld label="Straße" className="sm:col-span-3" {...ang(i, 'strasse')} onAuswahl={(a) => adresseUebernehmen(`angehoerige.${i}`, a)} />
                    <Feld label="Nr." className="sm:col-span-1" {...ang(i, 'hausnummer')} />
                    <Feld label="PLZ" inputMode="numeric" className="sm:col-span-1" {...ang(i, 'plz')} />
                    <Feld label="Ort" className="sm:col-span-1" {...ang(i, 'ort')} />
                  </AdressBlock>
                </div>
              </fieldset>
            ))}
          </div>
        )}
      </Karte>

      <Karte
        titel="Beteiligte Stellen"
        beschreibung="Behörden und Betreuungen, z. B. Polizei oder Betreuerin. Sie können die Rechnung bekommen."
      >
        <div className="space-y-3">
          {beteiligte.length > 0 && (
            <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
              {beteiligte.map((o) => (
                <li key={o.id} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span>
                    <span className="font-medium">{o.name}</span>
                    <span className="text-slate-500"> · {ORGANISATION_TYP[o.typ]}</span>
                    <span className="block text-xs text-slate-500">{kontaktText(o)}</span>
                  </span>
                  <Button variante="leise" className="px-2 py-1 text-xs text-red-700" onClick={() => stelleEntfernen(o.id)}>
                    Entfernen
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <StellenSuche
            stellen={[...stellen.values()].filter((o) => o.aktiv && !f.beteiligte.includes(o.id))}
            onWahl={stelleHinzufuegen}
            onNeu={(name) => setNeueStelle(name)}
          />
          {fehler['beteiligte'] && <p className="text-sm text-red-600">{fehler['beteiligte']}</p>}
        </div>
      </Karte>
      <Dialog offen={neueStelle !== null} titel="Neue Behörde oder Betreuung" onSchliessen={() => setNeueStelle(null)}>
        <OrganisationFormular
          titel="Neue Behörde oder Betreuung"
          typen={['betreuung', 'behoerde']}
          vorgaben={{ typ: 'betreuung', name: neueStelle ?? '', nachname: neueStelle ?? '' }}
          onFertig={(gespeichert) => {
            setNeueStelle(null)
            if (gespeichert) {
              setAngelegt((alt) => [...alt, gespeichert])
              stelleHinzufuegen(gespeichert)
            }
          }}
        />
      </Dialog>

      <Karte titel="Rechnung">
        <EmpfaengerAuswahl
          formular={f}
          institut={institute.find((o) => o.id === f.bestattungsinstitut_id)}
          stellen={beteiligte}
          onChange={(v) => setze('empfaenger', v)}
          fehler={fehler['empfaenger'] ?? fehler['empfaenger.index']}
        />
      </Karte>

      <Karte titel="Bemerkung">
        <Textbereich label="Interne Notiz" {...feld('bemerkung', f.bemerkung, (v) => setze('bemerkung', v))} />
      </Karte>

      <AdressWarnung offen={bestaetigung.offen} />
      <div className="flex justify-end gap-3">
        <Link to={auftrag ? `/auftraege/${auftrag.id}` : '/'} className="rounded-lg px-4 py-2 text-sm text-slate-600 hover:bg-slate-100">
          Abbrechen
        </Link>
        <Button type="submit" disabled={speichern.isPending}>
          {speichern.isPending ? 'Speichern …' : bestaetigung.offen.length ? 'Trotzdem speichern' : 'Speichern'}
        </Button>
      </div>
    </form>
  )
}

function EmpfaengerAuswahl({
  formular,
  institut,
  stellen,
  onChange,
  fehler,
}: {
  formular: Formular
  institut: Organisation | undefined
  stellen: Organisation[]
  onChange: (wert: string) => void
  fehler?: string
}) {
  const automatisch = automatischerEmpfaenger(institut, formular.angehoerige)
  const gerichte = stellen.filter((o) => o.typ === 'behoerde')
  return (
    <Auswahl
      label="Rechnung geht an"
      name="empfaenger"
      value={formular.empfaenger}
      fehler={fehler}
      hinweis={
        formular.empfaenger.startsWith('n:')
          ? 'Erben unbekannt: Die Rechnung lautet auf den Nachlass und geht per Post an das Nachlassgericht – mit der Bitte, die Erben mitzuteilen. Wiedervorlage nach drei Monaten.'
          : 'Automatisch: Institut, wenn es Rechnungen annimmt – sonst die erste Angehörige mit E-Mail, dann mit Postanschrift.'
      }
      onChange={(e) => onChange(e.target.value)}
    >
      <option value="automatisch">Automatisch: {automatisch ?? 'noch offen'}</option>
      {institut && nimmtRechnungenAn(institut) && (
        <option value="bestattungsinstitut">Bestattungsinstitut: {institut.name}</option>
      )}
      {formular.angehoerige.length > 0 && (
        <optgroup label="Angehörige">
          {formular.angehoerige.map((a, i) => (
            <option key={i} value={`a:${i}`}>
              {name(a, `Angehörige ${i + 1}`)}
              {a.verwandtschaft ? ` (${a.verwandtschaft})` : ''}
            </option>
          ))}
        </optgroup>
      )}
      {stellen.length > 0 && (
        <optgroup label="Beteiligte Stellen">
          {stellen.map((o) => (
            <option key={o.id} value={`b:${o.id}`}>
              {o.name} ({ORGANISATION_TYP[o.typ]})
            </option>
          ))}
        </optgroup>
      )}
      {gerichte.length > 0 && (
        <optgroup label="Nachlass (Erben unbekannt)">
          {gerichte.map((o) => (
            <option key={o.id} value={`n:${o.id}`}>
              Nachlass über {o.name}
            </option>
          ))}
        </optgroup>
      )}
    </Auswahl>
  )
}
