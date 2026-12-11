import { useState, type ChangeEvent, type FormEvent } from 'react'
import type { Organisation, OrganisationEingabe, OrganisationTyp } from '../api/client'
import { useOrganisationSpeichern } from '../api/hooks'
import { useAdressBestaetigung } from '../lib/adressen'
import { RECHNUNGSMODUS } from '../lib/empfaenger'
import { meldungAus, useFeldfehler } from '../lib/fehler'
import { ORGANISATION_TYP } from '../lib/organisation'
import { AdressBlock, AdressWarnung } from './AdressBlock'
import { StrassenFeld } from './StrassenFeld'
import { Auswahl, Button, Feld, Hinweis, Karte, Kontrollkaestchen, Textbereich } from './ui'

type Formular = Record<
  'name' | 'vorname' | 'nachname' | 'strasse' | 'hausnummer' | 'plz' | 'ort' | 'email' | 'telefon' | 'vermerk' | 'bemerkung',
  string
> & {
  typ: OrganisationEingabe['typ']
  anrede: '' | 'frau' | 'herr'
  beauftragung_erfragen: boolean
  auskunft_bestattungsinstitut: boolean
  rechnungsmodus: NonNullable<OrganisationEingabe['rechnungsmodus']>
  aktiv: boolean
}

const LEER: Formular = {
  typ: 'bestattungsinstitut',
  name: '',
  anrede: '',
  vorname: '',
  nachname: '',
  strasse: '',
  hausnummer: '',
  plz: '',
  ort: '',
  email: '',
  telefon: '',
  vermerk: '',
  bemerkung: '',
  rechnungsmodus: 'direkt',
  beauftragung_erfragen: false,
  auskunft_bestattungsinstitut: false,
  aktiv: true,
}

function ausOrganisation(o: Organisation): Formular {
  return Object.fromEntries(Object.entries({ ...LEER, ...o }).map(([k, v]) => [k, v ?? ''])) as unknown as Formular
}

function zuEingabe(f: Formular): OrganisationEingabe {
  const n = (v: string) => (v.trim() ? v.trim() : null)
  const betreuung = f.typ === 'betreuung'
  return {
    ...f,
    name: betreuung ? null : n(f.name),
    anrede: betreuung && f.anrede ? f.anrede : null,
    vorname: betreuung ? n(f.vorname) : null,
    nachname: betreuung ? n(f.nachname) : null,
    strasse: n(f.strasse),
    hausnummer: n(f.hausnummer),
    plz: n(f.plz),
    ort: n(f.ort),
    email: n(f.email),
    telefon: n(f.telefon),
    vermerk: f.rechnungsmodus === 'weiterleitung' ? n(f.vermerk) : null,
    bemerkung: n(f.bemerkung),
  }
}

/** Formular für Institute, Behörden und Betreuungen – auf der Verwaltungsseite und im Dialog
 *  beim Auftrag. */
export function OrganisationFormular({
  organisation,
  vorgaben,
  typen = ['bestattungsinstitut', 'behoerde', 'betreuung'],
  titel,
  onFertig,
}: {
  organisation?: Organisation
  vorgaben?: Partial<Formular>
  /** Wählbare Arten – eine einzige blendet die Auswahl aus (z. B. Institut aus dem Auftrag). */
  typen?: OrganisationTyp[]
  titel?: string
  onFertig: (gespeichert?: Organisation) => void
}) {
  const [f, setF] = useState<Formular>(organisation ? ausOrganisation(organisation) : { ...LEER, ...vorgaben })
  const speichern = useOrganisationSpeichern()
  const { fehler, gesamt, bearbeitet } = useFeldfehler(speichern.error)
  const bestaetigung = useAdressBestaetigung()
  const institut = f.typ === 'bestattungsinstitut'
  const betreuung = f.typ === 'betreuung'
  const typFest = typen.length === 1
  const feld = (k: keyof Formular & string) => ({
    name: k,
    value: String(f[k]),
    fehler: fehler[k],
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
      bearbeitet(k)
      bestaetigung.zuruecksetzen()
      setF({ ...f, [k]: e.target.value })
    },
  })

  async function absenden(e: FormEvent) {
    e.preventDefault()
    e.stopPropagation() // im Dialog: nicht zusätzlich das Auftragsformular absenden
    if (!(await bestaetigung.darfSpeichern([{ name: 'Adresse', adresse: f }]))) return
    speichern.mutate({ id: organisation?.id, eingabe: zuEingabe(f) }, { onSuccess: (o) => onFertig(o) })
  }

  return (
    <form onSubmit={absenden} noValidate>
      <Karte titel={titel ?? (organisation ? `${organisation.name} bearbeiten` : 'Neu anlegen')}>
        <div className="grid gap-4 sm:grid-cols-6">
          {speichern.isError && gesamt === 0 && (
            <div className="sm:col-span-6">
              <Hinweis art="fehler">{meldungAus(speichern.error, 'Speichern fehlgeschlagen')}</Hinweis>
            </div>
          )}
          {!typFest && (
            <Auswahl label="Art" className={betreuung ? 'sm:col-span-6' : 'sm:col-span-2'} {...feld('typ')}>
              {typen.map((t) => (
                <option key={t} value={t}>
                  {ORGANISATION_TYP[t]}
                </option>
              ))}
            </Auswahl>
          )}
          {betreuung ? (
            <>
              <Auswahl label="Anrede" className="sm:col-span-1" hinweis="für Mail und Brief" {...feld('anrede')}>
                <option value="">–</option>
                <option value="frau">Frau</option>
                <option value="herr">Herr</option>
              </Auswahl>
              <Feld label="Vorname" className="sm:col-span-2" {...feld('vorname')} />
              <Feld label="Nachname bzw. Büro" required className="sm:col-span-3" {...feld('nachname')} />
            </>
          ) : (
            <Feld label="Name" required className={typFest ? 'sm:col-span-6' : 'sm:col-span-4'} {...feld('name')} />
          )}
          <AdressBlock adresse={f} onVorschlag={(v) => setF({ ...f, ...v })}>
            <StrassenFeld
              label="Straße"
              className="sm:col-span-4"
              {...feld('strasse')}
              onAuswahl={(a) => {
                for (const k of ['strasse', 'hausnummer', 'plz', 'ort'] as const) bearbeitet(k)
                bestaetigung.zuruecksetzen()
                setF({ ...f, ...a })
              }}
            />
            <Feld label="Hausnummer" className="sm:col-span-2" {...feld('hausnummer')} />
            <Feld label="PLZ" inputMode="numeric" className="sm:col-span-2" {...feld('plz')} />
            <Feld label="Ort" className="sm:col-span-4" {...feld('ort')} />
          </AdressBlock>
          <Feld label="E-Mail" type="email" required={institut} className="sm:col-span-3" {...feld('email')} />
          <Feld label="Telefon" type="tel" className="sm:col-span-3" {...feld('telefon')} />
          {institut && (
            <Auswahl
              label="Rechnungen an dieses Institut"
              className="sm:col-span-6"
              hinweis="Bestimmt, wer bei „Automatisch“ die Rechnung bekommt."
              {...feld('rechnungsmodus')}
            >
              {Object.entries(RECHNUNGSMODUS).map(([wert, text]) => (
                <option key={wert} value={wert}>
                  {text}
                </option>
              ))}
            </Auswahl>
          )}
          {institut && (
            <div className="sm:col-span-6">
              <Kontrollkaestchen
                label="Beauftragung immer erfragen"
                hinweis="Vor der Rechnung per Anfrage bestätigen lassen, dass das Institut beauftragt wurde – z. B. weil es das wünscht. Wird bei neuen Aufträgen vorausgewählt."
                checked={f.beauftragung_erfragen}
                onChange={(e) => setF({ ...f, beauftragung_erfragen: e.target.checked })}
              />
            </div>
          )}
          {f.typ === 'behoerde' && (
            <div className="sm:col-span-6">
              <Kontrollkaestchen
                label="Gibt Auskunft zum beauftragten Bestattungsinstitut"
                hinweis="Z. B. die Städtischen Friedhöfe München. Sind weder Institut noch Angehörige bekannt, lässt sich hier am Auftrag per E-Mail nachfragen."
                checked={f.auskunft_bestattungsinstitut}
                onChange={(e) => setF({ ...f, auskunft_bestattungsinstitut: e.target.checked })}
              />
            </div>
          )}
          {institut && f.rechnungsmodus === 'weiterleitung' && (
            <Feld
              label="Vermerk über der Anschrift"
              className="sm:col-span-6"
              maxLength={100}
              placeholder="Zur Weiterleitung an die Angehörigen"
              hinweis="Leer lassen für den Standardvermerk"
              {...feld('vermerk')}
            />
          )}
          <Textbereich label="Bemerkung" className="sm:col-span-6" {...feld('bemerkung')} />
          {organisation && (
            <div className="sm:col-span-6">
              <Kontrollkaestchen
                label="Aktiv"
                hinweis="Deaktivierte erscheinen nicht mehr in der Auswahl."
                checked={f.aktiv}
                onChange={(e) => setF({ ...f, aktiv: e.target.checked })}
              />
            </div>
          )}
          <div className="sm:col-span-6">
            <AdressWarnung offen={bestaetigung.offen} />
          </div>
          <div className="flex justify-end gap-3 sm:col-span-6">
            <Button variante="leise" onClick={() => onFertig()}>
              Abbrechen
            </Button>
            <Button type="submit" disabled={speichern.isPending}>
              {bestaetigung.offen.length ? 'Trotzdem speichern' : 'Speichern'}
            </Button>
          </div>
        </div>
      </Karte>
    </form>
  )
}
