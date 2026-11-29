import { useState, type ChangeEvent, type FormEvent } from 'react'
import type { Stammdaten } from '../api/client'
import { useStammdaten, useStammdatenSpeichern } from '../api/hooks'
import { meldungAus, useFeldfehler } from '../lib/fehler'
import { AdressBlock, AdressWarnung } from '../components/AdressBlock'
import { ActualEinstellungen } from '../components/ActualEinstellungen'
import { MailEinstellungen } from '../components/MailEinstellungen'
import { Auswahl, Button, Feld, Hinweis, Karte, Kontrollkaestchen } from '../components/ui'
import { useAdressBestaetigung } from '../lib/adressen'

const BUNDESLAENDER = {
  BW: 'Baden-Württemberg', BY: 'Bayern', BE: 'Berlin', BB: 'Brandenburg', HB: 'Bremen', HH: 'Hamburg',
  HE: 'Hessen', MV: 'Mecklenburg-Vorpommern', NI: 'Niedersachsen', NW: 'Nordrhein-Westfalen',
  RP: 'Rheinland-Pfalz', SL: 'Saarland', SN: 'Sachsen', ST: 'Sachsen-Anhalt', SH: 'Schleswig-Holstein',
  TH: 'Thüringen',
}

const LEER: Stammdaten = {
  praxisname: '', berufsbezeichnung: '', zusatz: '', strasse: '', hausnummer: '', plz: '', ort: '',
  telefon: '', email: '', iban: '', kontoinhaber: '', bic: '', steuernummer: '', bundesland: 'BY',
  versand_wartezeit_werktage: 2,
  erinnerung_nach_tagen: 10,
  mahnfrist_tage: 14,
  anfrage_wartezeit_werktage: 2,
  anfrage_frist_tage: 7,
  anfragen_automatisch: true,
  nachfassen_nach_tagen: 14,
}

// Leere optionale Felder als null senden, damit die API-Validierung (z. B. E-Mail) nicht anschlägt.
function bereinigt(daten: Stammdaten): Stammdaten {
  return Object.fromEntries(Object.entries(daten).map(([k, v]) => [k, v === '' ? null : v])) as Stammdaten
}

function alsFormularwerte(daten: Stammdaten | null): Stammdaten {
  if (!daten) return LEER
  return { ...LEER, ...Object.fromEntries(Object.entries(daten).map(([k, v]) => [k, v ?? ''])) }
}

export function StammdatenSeite() {
  const { data, isLoading } = useStammdaten()
  if (isLoading || data === undefined) return <p className="text-sm text-slate-500">Lädt …</p>
  return (
    <div className="space-y-6">
      <StammdatenFormular anfangswerte={alsFormularwerte(data)} />
      {/* Eigenes Formular – nicht verschachtelt im Praxisdaten-Formular */}
      {data && <MailEinstellungen />}
      {data && <ActualEinstellungen />}
    </div>
  )
}

function StammdatenFormular({ anfangswerte }: { anfangswerte: Stammdaten }) {
  const speichern = useStammdatenSpeichern()
  const [werte, setWerte] = useState<Stammdaten>(anfangswerte)
  const bestaetigung = useAdressBestaetigung()
  const [kontoAbweichend, setKontoAbweichend] = useState(!!anfangswerte.kontoinhaber)
  const kontoinhaberFehlt = kontoAbweichend && !werte.kontoinhaber?.trim()
  const [kontoinhaberPruefen, setKontoinhaberPruefen] = useState(false)

  const { fehler, gesamt, bearbeitet } = useFeldfehler(speichern.error)
  const feld = (name: Exclude<keyof Stammdaten, 'anfragen_automatisch'>) => ({
    name,
    value: werte[name] ?? '',
    fehler: fehler[name],
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      bearbeitet(name)
      bestaetigung.zuruecksetzen()
      setWerte({ ...werte, [name]: e.target.value })
    },
  })

  async function absenden(e: FormEvent) {
    e.preventDefault()
    if (kontoinhaberFehlt) {
      setKontoinhaberPruefen(true)
      return
    }
    if (!(await bestaetigung.darfSpeichern([{ name: 'Praxisanschrift', adresse: werte }]))) return
    speichern.mutate(bereinigt(werte))
  }

  return (
    <form onSubmit={absenden} className="space-y-6" noValidate>
      <div>
        <h1 className="text-2xl font-semibold">Praxisdaten</h1>
        <p className="mt-1 text-sm text-slate-500">Erscheinen im Briefkopf und in der Fußzeile jeder Rechnung.</p>
      </div>

      {speichern.isSuccess && <Hinweis art="erfolg">Praxisdaten gespeichert.</Hinweis>}
      {speichern.isError && gesamt === 0 && (
        <Hinweis art="fehler">{meldungAus(speichern.error, 'Speichern fehlgeschlagen')}</Hinweis>
      )}

      <Karte titel="Praxis">
        <div className="grid gap-4 sm:grid-cols-2">
          <Feld label="Name auf der Rechnung" required className="sm:col-span-2" {...feld('praxisname')} />
          <Feld label="Berufsbezeichnung" {...feld('berufsbezeichnung')} />
          <Feld label="Zusatz" hinweis="z. B. Facharztbezeichnung" {...feld('zusatz')} />
        </div>
      </Karte>

      <Karte titel="Anschrift" beschreibung="Gleichzeitig Ausgangspunkt für die Berechnung von Wegegeld und Reiseentschädigung.">
        <div className="grid gap-4 sm:grid-cols-6">
          <AdressBlock adresse={werte} onVorschlag={(v) => setWerte({ ...werte, ...v })}>
            <Feld label="Straße" required className="sm:col-span-4" {...feld('strasse')} />
            <Feld label="Hausnummer" required className="sm:col-span-2" {...feld('hausnummer')} />
            <Feld label="PLZ" required inputMode="numeric" className="sm:col-span-2" {...feld('plz')} />
            <Feld label="Ort" required className="sm:col-span-4" {...feld('ort')} />
          </AdressBlock>
          <Feld label="Telefon" type="tel" className="sm:col-span-3" {...feld('telefon')} />
          <Feld label="E-Mail" type="email" className="sm:col-span-3" {...feld('email')} />
          <Auswahl label="Bundesland" className="sm:col-span-3" hinweis="Bestimmt die Feiertage für Zuschlag H" {...feld('bundesland')}>
            {Object.entries(BUNDESLAENDER).map(([kuerzel, name]) => (
              <option key={kuerzel} value={kuerzel}>
                {name}
              </option>
            ))}
          </Auswahl>
        </div>
      </Karte>

      <Karte titel="Bank & Steuer">
        <div className="grid gap-4 sm:grid-cols-6">
          <Feld label="IBAN" required className="sm:col-span-4" hinweis="Wird beim Speichern auf ihre Prüfziffer geprüft." {...feld('iban')} />
          <Feld label="BIC" className="sm:col-span-2" {...feld('bic')} />
          <div className="space-y-3 sm:col-span-6">
            <Kontrollkaestchen
              label="Kontoinhaber weicht vom Praxisnamen ab"
              hinweis="Banken gleichen bei Überweisungen den Namen mit der IBAN ab und warnen bei Abweichungen. Rechnung und GiroCode verwenden deshalb den Kontoinhaber."
              checked={kontoAbweichend}
              onChange={(e) => {
                setKontoAbweichend(e.target.checked)
                if (!e.target.checked) setWerte({ ...werte, kontoinhaber: '' })
              }}
            />
            {kontoAbweichend && (
              <Feld
                label="Kontoinhaber"
                required
                maxLength={70}
                hinweis="Genau so, wie der Name bei der Bank geführt wird."
                {...feld('kontoinhaber')}
                fehler={kontoinhaberPruefen && kontoinhaberFehlt ? 'Pflichtfeld' : fehler.kontoinhaber}
              />
            )}
          </div>
          <Feld label="Steuernummer" className="sm:col-span-3" {...feld('steuernummer')} />
        </div>
      </Karte>

      <Karte titel="Versand">
        <div className="grid gap-4 sm:grid-cols-6">
          <Feld
            label="Wartefrist in Werktagen"
            type="number"
            min={0}
            max={10}
            className="sm:col-span-2"
            {...feld('versand_wartezeit_werktage')}
          />
          <p className="self-center text-sm text-slate-500 sm:col-span-4">
            Freigegebene Rechnungen gehen frühestens so viele Werktage nach der Leichenschau hinaus – immer um 9 Uhr,
            nie am Wochenende oder an Feiertagen.
          </p>
        </div>
      </Karte>

      <Karte titel="Zahlungserinnerung und Mahnung">
        <div className="grid gap-4 sm:grid-cols-6">
          <Feld
            label="Erinnerung nach (Tage)"
            type="number"
            min={0}
            max={90}
            className="sm:col-span-2"
            {...feld('erinnerung_nach_tagen')}
          />
          <p className="self-center text-sm text-slate-500 sm:col-span-4">
            Die Zahlungserinnerung wird so viele Tage nach Ablauf des Zahlungsziels (30 Tage ab Zugang) fällig.
          </p>
          <Feld
            label="Neue Frist (Tage)"
            type="number"
            min={7}
            max={60}
            className="sm:col-span-2"
            {...feld('mahnfrist_tage')}
          />
          <p className="self-center text-sm text-slate-500 sm:col-span-4">
            Frist in Erinnerung und Mahnung, ab Zugang. Ist sie abgelaufen, wird die nächste Stufe fällig. Gemahnt
            werden nur Angehörige, ohne Gebühren. Nichts geht ohne Ihre Freigabe hinaus.
          </p>
          <Feld
            label="Institute: nachfassen nach (Tage)"
            type="number"
            min={0}
            max={90}
            className="sm:col-span-2"
            {...feld('nachfassen_nach_tagen')}
          />
          <p className="self-center text-sm text-slate-500 sm:col-span-4">
            Institute und Behörden werden nicht gemahnt. So viele Tage nach Ablauf des Zahlungsziels erscheinen sie in
            der Übersicht unter „Zu tun“ – vorher nur als Hinweis.
          </p>
        </div>
      </Karte>

      <Karte titel="Anfragen an Institute">
        <div className="grid gap-4 sm:grid-cols-6">
          <div className="sm:col-span-6">
            <Kontrollkaestchen
              label="Anfragen automatisch senden"
              hinweis="Sobald ein Fall anfragbar ist, geht die Anfrage am Werktag um 9 Uhr hinaus – gebündelt je Institut. Ausgeschaltet senden Sie unter „Anfragen“ von Hand."
              checked={werte.anfragen_automatisch ?? true}
              onChange={(e) => setWerte({ ...werte, anfragen_automatisch: e.target.checked })}
            />
          </div>
          <Feld
            label="Anfragen nach (Werktage)"
            type="number"
            min={0}
            max={20}
            className="sm:col-span-2"
            {...feld('anfrage_wartezeit_werktage')}
          />
          <p className="self-center text-sm text-slate-500 sm:col-span-4">
            So viele Werktage nach der Leichenschau wird ein Fall zur Anfrage vorgeschlagen – vorher wissen Institute oft
            noch nichts davon.
          </p>
          <Feld label="Frist (Tage)" type="number" min={1} max={60} className="sm:col-span-2" {...feld('anfrage_frist_tage')} />
          <p className="self-center text-sm text-slate-500 sm:col-span-4">
            So lange wird auf die Antwort gewartet; danach wird die Wiedervorlage fällig.
          </p>
        </div>
      </Karte>

      <AdressWarnung offen={bestaetigung.offen} />
      <div className="flex justify-end">
        <Button type="submit" disabled={speichern.isPending}>
          {speichern.isPending ? 'Speichern …' : bestaetigung.offen.length ? 'Trotzdem speichern' : 'Speichern'}
        </Button>
      </div>
    </form>
  )
}
