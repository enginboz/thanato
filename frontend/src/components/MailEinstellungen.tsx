import { useState, type FormEvent } from 'react'
import type { MailDaten, MailEingabe } from '../api/client'
import { useMailEinstellungen, useMailSpeichern, useTestmail } from '../api/hooks'
import { meldungAus, useFeldfehler } from '../lib/fehler'
import { Auswahl, Button, Feld, Hinweis, Karte, Kontrollkaestchen, Laedt } from './ui'

const LEER: MailEingabe = {
  smtp_host: '',
  smtp_port: 587,
  tls: 'starttls',
  zertifikat_pruefen: true,
  benutzer: '',
  passwort: '',
  absender: '',
}

function ausDaten(d: MailDaten): MailEingabe {
  if (!d.smtp_host) return LEER
  return {
    smtp_host: d.smtp_host,
    smtp_port: d.smtp_port ?? 587,
    tls: d.tls ?? 'starttls',
    zertifikat_pruefen: d.zertifikat_pruefen ?? true,
    benutzer: d.benutzer ?? '',
    passwort: '',
    absender: d.absender ?? '',
  }
}

export function MailEinstellungen() {
  const { data, isLoading } = useMailEinstellungen()
  if (isLoading || !data) return <Laedt />
  return <MailFormular daten={data} />
}

function MailFormular({ daten }: { daten: MailDaten }) {
  const [f, setF] = useState<MailEingabe>(ausDaten(daten))
  const speichern = useMailSpeichern()
  const testmail = useTestmail()
  const { fehler, gesamt, bearbeitet } = useFeldfehler(speichern.error)
  const feld = (k: keyof MailEingabe) => ({
    name: `mail_${k}`,
    value: String(f[k] ?? ''),
    fehler: fehler[k],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      bearbeitet(k)
      setF({ ...f, [k]: k === 'smtp_port' ? Number(e.target.value) : e.target.value })
    },
  })

  function absenden(e: FormEvent) {
    e.preventDefault()
    speichern.mutate({ ...f, passwort: f.passwort || null })
  }

  return (
    <form onSubmit={absenden} noValidate>
      <Karte titel="E-Mail-Versand" beschreibung="Zugang zum Postausgang (SMTP) der Praxis.">
        <div className="grid gap-4 sm:grid-cols-6">
          <div className="sm:col-span-6">
            {daten.modus === 'fake' ? (
              <Hinweis art="info">
                Fake-Modus: Es werden <strong>keine</strong> E-Mails verschickt – Versände werden nur
                protokolliert. Echter Versand wird auf dem Server eingeschaltet (THANATO_MAILVERSAND=smtp).
              </Hinweis>
            ) : (
              <Hinweis art="erfolg">Echter Versand ist eingeschaltet.</Hinweis>
            )}
          </div>
          {speichern.isSuccess && (
            <div className="sm:col-span-6">
              <Hinweis art="erfolg">E-Mail-Einstellungen gespeichert.</Hinweis>
            </div>
          )}
          {speichern.isError && gesamt === 0 && (
            <div className="sm:col-span-6">
              <Hinweis art="fehler">{meldungAus(speichern.error, 'Speichern fehlgeschlagen')}</Hinweis>
            </div>
          )}
          <Feld label="SMTP-Server" required className="sm:col-span-4" placeholder="z. B. 127.0.0.1" {...feld('smtp_host')} />
          <Feld label="Port" type="number" required className="sm:col-span-2" {...feld('smtp_port')} />
          <Auswahl label="Verschlüsselung" className="sm:col-span-2" {...feld('tls')}>
            <option value="starttls">STARTTLS</option>
            <option value="ssl">SSL/TLS</option>
          </Auswahl>
          <Feld label="Benutzer" required className="sm:col-span-4" autoComplete="off" {...feld('benutzer')} />
          <Feld
            label="Passwort"
            type="password"
            autoComplete="new-password"
            className="sm:col-span-3"
            hinweis={daten.passwort_gesetzt ? 'Gespeichert – leer lassen, um es zu behalten.' : 'Wird verschlüsselt gespeichert.'}
            {...feld('passwort')}
          />
          <Feld label="Absenderadresse" type="email" required className="sm:col-span-3" {...feld('absender')} />
          <div className="sm:col-span-6">
            <Kontrollkaestchen
              label="Zertifikat des Servers prüfen"
              hinweis="Nur abschalten für eine lokale Brücke mit selbstsigniertem Zertifikat (z. B. Proton Mail Bridge)."
              checked={f.zertifikat_pruefen ?? true}
              onChange={(e) => setF({ ...f, zertifikat_pruefen: e.target.checked })}
            />
          </div>
          {testmail.isSuccess && (
            <div className="sm:col-span-6">
              <Hinweis art="erfolg">{testmail.data}</Hinweis>
            </div>
          )}
          {testmail.isError && (
            <div className="sm:col-span-6">
              <Hinweis art="fehler">{meldungAus(testmail.error, 'Testmail fehlgeschlagen')}</Hinweis>
            </div>
          )}
          <div className="flex justify-end gap-3 sm:col-span-6">
            <Button variante="zweitrangig" disabled={testmail.isPending} onClick={() => testmail.mutate()}>
              {testmail.isPending ? 'Sende …' : 'Testmail senden'}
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
