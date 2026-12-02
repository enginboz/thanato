import { useState } from 'react'
import { useSelbstVerschickt } from '../api/hooks'
import { meldungAus } from '../lib/fehler'
import { heuteIso } from '../lib/format'
import { Auswahl, Button, Feld, Hinweis } from './ui'

/** Eine schon erstellte Rechnung wurde selbst verschickt: nur erfassen, Thanato sendet nichts. */
export function SelbstVerschicktFormular({
  auftragId,
  nummer,
  rechnungsdatum,
  perPost,
  onFertig,
}: {
  auftragId: string
  nummer: string
  rechnungsdatum: string
  perPost: boolean
  onFertig: () => void
}) {
  const heute = heuteIso()
  const [am, setAm] = useState(heute)
  const [weg, setWeg] = useState<'email' | 'post'>(perPost ? 'post' : 'email')
  const [notiz, setNotiz] = useState('')
  const erfassen = useSelbstVerschickt()
  return (
    <div className="space-y-3 rounded-md bg-slate-50 p-4 text-sm">
      <p className="text-slate-600">
        Thanato verschickt nichts. {nummer} gilt als versendet, das Zahlungsziel läuft ab diesem Tag.
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Feld label="Verschickt am" type="date" name="selbst_am" required min={rechnungsdatum} max={heute} value={am} onChange={(e) => setAm(e.target.value)} />
        <Auswahl label="Weg" name="selbst_weg" value={weg} onChange={(e) => setWeg(e.target.value === 'post' ? 'post' : 'email')}>
          <option value="email">E-Mail</option>
          <option value="post">Post</option>
        </Auswahl>
        <Feld
          label="Notiz (optional)"
          name="selbst_notiz"
          className="sm:col-span-2"
          maxLength={500}
          placeholder="z. B. an die Sachbearbeiterin, mit Frage nach dem Stand"
          value={notiz}
          onChange={(e) => setNotiz(e.target.value)}
        />
      </div>
      {erfassen.isError && <Hinweis art="fehler">{meldungAus(erfassen.error)}</Hinweis>}
      <div className="flex justify-end gap-2">
        <Button variante="leise" onClick={onFertig}>
          Abbrechen
        </Button>
        <Button
          disabled={!am || am < rechnungsdatum || am > heute || erfassen.isPending}
          onClick={() => erfassen.mutate({ auftragId, am, weg, notiz }, { onSuccess: onFertig })}
        >
          Als selbst verschickt erfassen
        </Button>
      </div>
    </div>
  )
}
