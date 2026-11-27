import { useState, type FormEvent } from 'react'
import type { ActualDaten, ActualEingabe } from '../api/client'
import { useActualEinstellungen, useActualSpeichern, useActualTesten } from '../api/hooks'
import { meldungAus, useFeldfehler } from '../lib/fehler'
import { Button, Feld, Hinweis, Karte, Kontrollkaestchen, Laedt } from './ui'

type Anteil = { kategorie: string; prozent: string }

type Formular = Omit<ActualEingabe, 'aufteilung'> & { aufteilung: Anteil[] }

const LEER: Formular = {
  aktiv: true,
  server_url: '',
  passwort: '',
  datei: '',
  datei_passwort: '',
  datei_passwort_entfernen: false,
  konto: '',
  empfaenger: 'Leichenschau',
  rest_kategorie: '',
  aufteilung: [],
}

function ausDaten(d: ActualDaten): Formular {
  if (!d.eingerichtet) return LEER
  return {
    ...LEER,
    aktiv: d.aktiv ?? true,
    server_url: d.server_url ?? '',
    datei: d.datei ?? '',
    konto: d.konto ?? '',
    empfaenger: d.empfaenger ?? 'Leichenschau',
    rest_kategorie: d.rest_kategorie ?? '',
    aufteilung: (d.aufteilung ?? []).map((a) => ({ kategorie: a.kategorie, prozent: String(Number(a.prozent)).replace('.', ',') })),
  }
}

/** Buchung der Zahlungseingänge in Actual Budget: Zugang und Aufteilung auf Kategorien. */
export function ActualEinstellungen() {
  const { data, isLoading } = useActualEinstellungen()
  if (isLoading || !data) return <Laedt />
  return <ActualFormular daten={data} />
}

function ActualFormular({ daten }: { daten: ActualDaten }) {
  const [f, setF] = useState<Formular>(ausDaten(daten))
  const speichern = useActualSpeichern()
  const testen = useActualTesten()
  const { fehler, gesamt, bearbeitet } = useFeldfehler(speichern.error)
  const feld = (k: 'server_url' | 'passwort' | 'datei' | 'datei_passwort' | 'konto' | 'empfaenger' | 'rest_kategorie') => ({
    name: `actual_${k}`,
    value: String(f[k] ?? ''),
    fehler: fehler[k],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
      bearbeitet(k)
      setF({ ...f, [k]: e.target.value })
    },
  })
  const anteil = (i: number, k: keyof Anteil, wert: string) =>
    setF({ ...f, aufteilung: f.aufteilung.map((a, j) => (j === i ? { ...a, [k]: wert } : a)) })
  const prozentSumme = f.aufteilung.reduce((s, a) => s + (Number(a.prozent.replace(',', '.')) || 0), 0)

  function absenden(e: FormEvent) {
    e.preventDefault()
    speichern.mutate({
      ...f,
      passwort: f.passwort || null,
      datei_passwort: f.datei_passwort || null,
      aufteilung: f.aufteilung.map((a) => ({ kategorie: a.kategorie.trim(), prozent: a.prozent.replace(',', '.').trim() })),
    })
  }

  return (
    <form onSubmit={absenden} noValidate>
      <Karte
        titel="Buchhaltung (Actual)"
        beschreibung="Zahlungseingänge werden automatisch in Actual Budget gebucht – aufgeteilt auf Kategorien, z. B. Rücklagen für die Steuer."
      >
        <div className="grid gap-4 sm:grid-cols-6">
          {speichern.isSuccess && (
            <div className="sm:col-span-6">
              <Hinweis art="erfolg">Einstellungen gespeichert.</Hinweis>
            </div>
          )}
          {speichern.isError && gesamt === 0 && (
            <div className="sm:col-span-6">
              <Hinweis art="fehler">{meldungAus(speichern.error, 'Speichern fehlgeschlagen')}</Hinweis>
            </div>
          )}
          <div className="sm:col-span-6">
            <Kontrollkaestchen
              label="Zahlungseingänge in Actual buchen"
              hinweis="Ausgeschaltet wird nichts gebucht. Gilt für Zahlungen, die ab dann erfasst werden."
              checked={f.aktiv ?? true}
              onChange={(e) => setF({ ...f, aktiv: e.target.checked })}
            />
          </div>
          <Feld label="Server" required className="sm:col-span-3" placeholder="z. B. http://actual:5006" {...feld('server_url')} />
          <Feld
            label="Passwort des Servers"
            type="password"
            autoComplete="new-password"
            className="sm:col-span-3"
            hinweis={daten.passwort_gesetzt ? 'Gespeichert – leer lassen, um es zu behalten.' : 'Wird verschlüsselt gespeichert.'}
            {...feld('passwort')}
          />
          <Feld label="Budget-Datei" required className="sm:col-span-3" hinweis="Name wie in Actual angezeigt" {...feld('datei')} />
          <Feld
            label="Passwort der Budget-Datei"
            type="password"
            autoComplete="new-password"
            className="sm:col-span-3"
            hinweis={daten.datei_passwort_gesetzt ? 'Gespeichert – leer lassen, um es zu behalten.' : 'Nur bei Ende-zu-Ende-Verschlüsselung'}
            {...feld('datei_passwort')}
          />
          <Feld label="Konto" required className="sm:col-span-3" {...feld('konto')} />
          <Feld label="Empfänger in Actual" required className="sm:col-span-3" {...feld('empfaenger')} />

          <div className="space-y-2 sm:col-span-6">
            <p className="text-sm font-medium text-slate-700">Aufteilung</p>
            <p className="text-sm text-slate-500">
              {'{jahr}'} bzw. {'{jj}'} im Namen steht für das Jahr des Zahlungseingangs – z. B. „Steuer '{'{jj}'}“ → „Steuer '27“.
            </p>
            {f.aufteilung.map((a, i) => (
              <div key={i} className="flex items-end gap-2">
                <Feld label={i === 0 ? 'Kategorie' : ''} aria-label={`Kategorie ${i + 1}`} name={`anteil_${i}_kategorie`} className="flex-1" value={a.kategorie} onChange={(e) => anteil(i, 'kategorie', e.target.value)} />
                <Feld label={i === 0 ? 'Prozent' : ''} aria-label={`Prozent ${i + 1}`} name={`anteil_${i}_prozent`} inputMode="decimal" className="w-28" value={a.prozent} onChange={(e) => anteil(i, 'prozent', e.target.value)} />
                <Button variante="leise" className="px-2 py-2 text-red-700" onClick={() => setF({ ...f, aufteilung: f.aufteilung.filter((_, j) => j !== i) })}>
                  Entfernen
                </Button>
              </div>
            ))}
            <Button variante="zweitrangig" className="px-3 py-1.5" onClick={() => setF({ ...f, aufteilung: [...f.aufteilung, { kategorie: '', prozent: '' }] })}>
              Anteil hinzufügen
            </Button>
          </div>
          <Feld
            label="Rest in Kategorie"
            required
            className="sm:col-span-3"
            hinweis={`Bekommt ${(100 - prozentSumme).toLocaleString('de-DE', { maximumFractionDigits: 3 })} % (und die Rundungsdifferenz)`}
            {...feld('rest_kategorie')}
          />

          {testen.isSuccess && (
            <div className="sm:col-span-6">
              <Hinweis art="erfolg">{testen.data}</Hinweis>
            </div>
          )}
          {testen.isError && (
            <div className="sm:col-span-6">
              <Hinweis art="fehler">{meldungAus(testen.error, 'Verbindungstest fehlgeschlagen')}</Hinweis>
            </div>
          )}
          <div className="flex justify-end gap-3 sm:col-span-6">
            <Button variante="zweitrangig" disabled={!daten.eingerichtet || testen.isPending} onClick={() => testen.mutate()}>
              {testen.isPending ? 'Prüfe …' : 'Verbindung testen'}
            </Button>
            <Button type="submit" disabled={speichern.isPending}>
              Speichern
            </Button>
          </div>
        </div>
      </Karte>
    </form>
  )
}
