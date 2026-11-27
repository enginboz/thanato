import { useState } from 'react'
import { useZahlungErfassen } from '../api/hooks'
import { meldungAus } from '../lib/fehler'
import { euro, heuteIso } from '../lib/format'
import { betragAusEingabe, betragFuerEingabe, summeBetraege } from '../lib/geld'
import { Dialog } from './Dialog'
import { Button, Feld, Hinweis, Kontrollkaestchen } from './ui'

export type ZuZahlen = { id: string; nummer: string; summe: string }

/** Zahlungseingang erfassen – für eine Rechnung oder mehrere (Sammelzahlung). Der Betrag ist mit
 *  der Summe vorbelegt; weicht er ab, muss das bestätigt werden. */
export function ZahlungDialog({
  rechnungen,
  onSchliessen,
}: {
  /** leer = Dialog geschlossen */
  rechnungen: ZuZahlen[]
  onSchliessen: (erfasst: boolean) => void
}) {
  const offen = rechnungen.length > 0
  return (
    <Dialog
      offen={offen}
      titel={rechnungen.length > 1 ? 'Sammelzahlung erfassen' : 'Zahlung erfassen'}
      onSchliessen={() => onSchliessen(false)}
    >
      {offen && <Formular key={rechnungen.map((r) => r.id).join()} rechnungen={rechnungen} onSchliessen={onSchliessen} />}
    </Dialog>
  )
}

function Formular({ rechnungen, onSchliessen }: { rechnungen: ZuZahlen[]; onSchliessen: (erfasst: boolean) => void }) {
  const summe = summeBetraege(rechnungen.map((r) => r.summe))
  const [eingangAm, setEingangAm] = useState(heuteIso())
  const [betragText, setBetragText] = useState(betragFuerEingabe(summe))
  const [zahler, setZahler] = useState('')
  const [bestaetigt, setBestaetigt] = useState(false)
  const erfassen = useZahlungErfassen()

  const betrag = betragAusEingabe(betragText)
  const differenz = betrag === null ? null : summeBetraege([betrag, `-${summe}`])
  const weichtAb = differenz !== null && Number(differenz) !== 0
  const sammel = rechnungen.length > 1

  return (
    <form
      className="mx-auto max-w-xl space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-lg"
      onSubmit={(e) => {
        e.preventDefault()
        e.stopPropagation()
        if (betrag === null) return
        erfassen.mutate(
          { rechnungIds: rechnungen.map((r) => r.id), eingangAm, betrag, zahler: zahler.trim(), abweichungBestaetigt: weichtAb && bestaetigt },
          { onSuccess: () => onSchliessen(true) },
        )
      }}
    >
      <h2 className="text-base font-semibold">{sammel ? 'Sammelzahlung erfassen' : 'Zahlung erfassen'}</h2>
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
        {rechnungen.map((r) => (
          <li key={r.id} className="flex justify-between px-3 py-1.5">
            <span>{r.nummer}</span>
            <span className="tabular-nums">{euro(r.summe)}</span>
          </li>
        ))}
        {sammel && (
          <li className="flex justify-between bg-slate-50 px-3 py-1.5 font-medium">
            <span>Summe</span>
            <span className="tabular-nums">{euro(summe)}</span>
          </li>
        )}
      </ul>
      <div className="grid gap-4 sm:grid-cols-2">
        <Feld label="Eingang am" type="date" name="eingang_am" max={heuteIso()} required value={eingangAm} onChange={(e) => setEingangAm(e.target.value)} />
        <Feld
          label="Betrag (€)"
          name="betrag"
          inputMode="decimal"
          required
          value={betragText}
          fehler={betrag === null && betragText.trim() ? 'Bitte einen Betrag wie 179,50 eingeben' : undefined}
          onChange={(e) => {
            setBetragText(e.target.value)
            setBestaetigt(false)
          }}
        />
        <Feld
          label="Zahler (optional)"
          name="zahler"
          className="sm:col-span-2"
          maxLength={200}
          placeholder="z. B. Bestattungsinstitut oder „bar übergeben“"
          value={zahler}
          onChange={(e) => setZahler(e.target.value)}
        />
      </div>
      {weichtAb && differenz !== null && (
        <Hinweis art="info">
          Der Betrag ist {euro(String(Math.abs(Number(differenz))))} {Number(differenz) > 0 ? 'mehr' : 'weniger'} als die Summe der
          Rechnungen. Die {sammel ? 'Rechnungen gelten' : 'Rechnung gilt'} trotzdem als bezahlt; die Differenz wird im Verlauf
          festgehalten.
          <div className="mt-2">
            <Kontrollkaestchen label="Abweichung bestätigen" checked={bestaetigt} onChange={(e) => setBestaetigt(e.target.checked)} />
          </div>
        </Hinweis>
      )}
      {erfassen.isError && <Hinweis art="fehler">{meldungAus(erfassen.error)}</Hinweis>}
      <div className="flex justify-end gap-3">
        <Button variante="leise" onClick={() => onSchliessen(false)}>
          Abbrechen
        </Button>
        <Button type="submit" disabled={betrag === null || (weichtAb && !bestaetigt) || erfassen.isPending}>
          Zahlung erfassen
        </Button>
      </div>
    </form>
  )
}
