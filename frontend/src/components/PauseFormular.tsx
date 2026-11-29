import { useState } from 'react'
import { heuteIso } from '../lib/format'
import { inTagen, SCHNELLWAHL } from '../lib/wiedervorlage'
import { Button, Feld } from './ui'

/** Mahnen pausieren – nur mit Wiedervorlage, damit der Fall nicht in Vergessenheit gerät. */
export function PauseFormular({
  name,
  laeuft,
  onPausieren,
  onAbbrechen,
}: {
  name: string
  laeuft: boolean
  onPausieren: (bis: string, notiz: string) => void
  onAbbrechen: () => void
}) {
  const heute = heuteIso()
  const [bis, setBis] = useState(inTagen(heute, 14))
  const [notiz, setNotiz] = useState('')
  return (
    <div className="space-y-2 rounded-md bg-slate-50 p-3 text-left text-sm">
      <p className="text-slate-600">Bis zur Wiedervorlage wird nicht gemahnt. Dann erscheint der Fall wieder in der Übersicht.</p>
      <div className="flex flex-wrap items-end gap-2">
        <Feld label="Wiedervorlage am" type="date" name={`${name}_bis`} required min={heute} value={bis} onChange={(e) => setBis(e.target.value)} />
        <Feld
          label="Notiz (optional)"
          name={`${name}_notiz`}
          className="min-w-40 flex-1"
          maxLength={500}
          placeholder="z. B. Nachlassgericht angeschrieben"
          value={notiz}
          onChange={(e) => setNotiz(e.target.value)}
        />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {SCHNELLWAHL.map((s) => (
          <button key={s.tage} type="button" className="rounded-full border border-slate-300 px-2 py-0.5 text-xs text-slate-600 hover:bg-white" onClick={() => setBis(inTagen(heute, s.tage))}>
            {s.text}
          </button>
        ))}
        <span className="flex-1" />
        <Button variante="leise" className="px-2 py-1.5" onClick={onAbbrechen}>
          Abbrechen
        </Button>
        <Button className="px-3 py-1.5" disabled={!bis || bis < heute || laeuft} onClick={() => onPausieren(bis, notiz)}>
          Pausieren
        </Button>
      </div>
    </div>
  )
}
