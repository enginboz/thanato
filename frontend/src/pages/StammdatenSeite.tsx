import { useState, type ChangeEvent, type FormEvent } from 'react'
import type { Stammdaten } from '../api/client'
import { useStammdaten, useStammdatenSpeichern } from '../api/hooks'
import { feldfehlerAus, meldungAus } from '../lib/fehler'
import { Button, Feld, Hinweis, Karte } from '../components/ui'

const LEER: Stammdaten = {
  praxisname: '', berufsbezeichnung: '', zusatz: '', strasse: '', hausnummer: '', plz: '', ort: '',
  telefon: '', email: '', iban: '', bic: '', steuernummer: '',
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
  return <StammdatenFormular anfangswerte={alsFormularwerte(data)} />
}

function StammdatenFormular({ anfangswerte }: { anfangswerte: Stammdaten }) {
  const speichern = useStammdatenSpeichern()
  const [werte, setWerte] = useState<Stammdaten>(anfangswerte)

  const fehler = speichern.isError ? feldfehlerAus(speichern.error) : {}
  const feld = (name: keyof Stammdaten) => ({
    name,
    value: werte[name] ?? '',
    fehler: fehler[name],
    onChange: (e: ChangeEvent<HTMLInputElement>) => setWerte({ ...werte, [name]: e.target.value }),
  })

  function absenden(e: FormEvent) {
    e.preventDefault()
    speichern.mutate(bereinigt(werte))
  }

  return (
    <form onSubmit={absenden} className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Praxisdaten</h1>
        <p className="mt-1 text-sm text-slate-500">Erscheinen im Briefkopf und in der Fußzeile jeder Rechnung.</p>
      </div>

      {speichern.isSuccess && <Hinweis art="erfolg">Praxisdaten gespeichert.</Hinweis>}
      {speichern.isError && Object.keys(fehler).length === 0 && (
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
          <Feld label="Straße" required className="sm:col-span-4" {...feld('strasse')} />
          <Feld label="Hausnummer" required className="sm:col-span-2" {...feld('hausnummer')} />
          <Feld label="PLZ" required inputMode="numeric" className="sm:col-span-2" {...feld('plz')} />
          <Feld label="Ort" required className="sm:col-span-4" {...feld('ort')} />
          <Feld label="Telefon" type="tel" className="sm:col-span-3" {...feld('telefon')} />
          <Feld label="E-Mail" type="email" className="sm:col-span-3" {...feld('email')} />
        </div>
      </Karte>

      <Karte titel="Bank & Steuer">
        <div className="grid gap-4 sm:grid-cols-6">
          <Feld label="IBAN" required className="sm:col-span-4" hinweis="Wird beim Speichern auf ihre Prüfziffer geprüft." {...feld('iban')} />
          <Feld label="BIC" className="sm:col-span-2" {...feld('bic')} />
          <Feld label="Steuernummer" className="sm:col-span-3" {...feld('steuernummer')} />
        </div>
      </Karte>

      <div className="flex justify-end">
        <Button type="submit" disabled={speichern.isPending}>
          {speichern.isPending ? 'Speichern …' : 'Speichern'}
        </Button>
      </div>
    </form>
  )
}
