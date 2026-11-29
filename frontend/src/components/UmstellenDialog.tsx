import { useState } from 'react'
import { useAnAngehoerige } from '../api/hooks'
import { meldungAus } from '../lib/fehler'
import { Dialog } from './Dialog'
import { Button, Feld, Hinweis, Kontrollkaestchen } from './ui'

/** Institut zahlt nicht: in einem Schritt stornieren, an die Angehörigen stellen und das Institut
 *  auf Wunsch künftig als „nimmt keine Rechnungen an“ führen. */
export function UmstellenDialog({
  offen,
  auftragId,
  institut,
  onSchliessen,
  onFertig,
}: {
  offen: boolean
  auftragId: string
  institut: string
  onSchliessen: () => void
  onFertig?: () => void
}) {
  const [grund, setGrund] = useState('Institut zahlt nicht')
  const [sperren, setSperren] = useState(true)
  const umstellen = useAnAngehoerige()

  return (
    <Dialog offen={offen} titel="An Angehörige umstellen" onSchliessen={onSchliessen}>
      <div className="space-y-4 rounded-xl bg-white p-6">
        <h2 className="text-lg font-semibold">An Angehörige umstellen</h2>
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>Die Rechnung an {institut} wird storniert.</li>
          <li>Rechnungsempfänger werden die Angehörigen – zuerst mit E-Mail, sonst mit Postanschrift.</li>
          <li>Der Auftrag liegt danach wieder zur Freigabe bereit; die neue Rechnung prüfen Sie vor dem Versand.</li>
        </ol>
        <Feld label="Grund für das Storno" name="umstellen_grund" maxLength={500} value={grund} onChange={(e) => setGrund(e.target.value)} />
        <Kontrollkaestchen
          label={`${institut} künftig als „nimmt keine Rechnungen an“ führen`}
          hinweis="Neue Aufträge mit diesem Institut gehen dann gleich an die Angehörigen. Lässt sich in den Stammdaten jederzeit ändern."
          checked={sperren}
          onChange={(e) => setSperren(e.target.checked)}
        />
        {umstellen.isError && <Hinweis art="fehler">{meldungAus(umstellen.error)}</Hinweis>}
        <div className="flex justify-end gap-3">
          <Button variante="leise" onClick={onSchliessen}>
            Abbrechen
          </Button>
          <Button
            disabled={umstellen.isPending}
            onClick={() =>
              umstellen.mutate(
                { auftragId, grund, institutSperren: sperren },
                {
                  onSuccess: () => {
                    onSchliessen()
                    onFertig?.()
                  },
                },
              )
            }
          >
            {umstellen.isPending ? 'Stelle um …' : 'Umstellen'}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
