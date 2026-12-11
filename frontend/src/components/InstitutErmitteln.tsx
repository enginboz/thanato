import { useState } from 'react'
import type { Auftrag, Organisation } from '../api/client'
import { useErmittlungVorschau, useInstitutErfragen, useInstitutErmittelt, useOrganisationen } from '../api/hooks'
import { meldungAus } from '../lib/fehler'
import { Dialog } from './Dialog'
import { InstitutFeld } from './InstitutFeld'
import { OrganisationFormular } from './OrganisationFormular'
import { Auswahl, Button, Feld, Hinweis, Laedt } from './ui'

/** Weder Institut noch erreichbare Angehörige: bei einer Auskunftsstelle (z. B. Städtische
 *  Friedhöfe München) erfragen, welches Bestattungsinstitut beauftragt wurde – und die Antwort
 *  erfassen. Ein genanntes Institut gilt als beauftragt. */
export function InstitutErmitteln({ auftrag }: { auftrag: Auftrag }) {
  const { data: behoerden = [] } = useOrganisationen('behoerde')
  const stellen = behoerden.filter((o) => o.auskunft_bestattungsinstitut && o.email)
  const [offen, setOffen] = useState<'erfragen' | 'antwort' | null>(null)

  if (auftrag.institut_erfragt) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">
        <span>Das Bestattungsinstitut ist angefragt – die Antwort steht aus.</span>
        <Button variante="zweitrangig" className="px-3 py-1" onClick={() => setOffen('antwort')}>
          Antwort erfassen …
        </Button>
        <Dialog offen={offen === 'antwort'} titel="Antwort erfassen" onSchliessen={() => setOffen(null)}>
          <AntwortFormular auftrag={auftrag} onFertig={() => setOffen(null)} />
        </Dialog>
      </div>
    )
  }
  if (auftrag.bestattungsinstitut || auftrag.empfaenger || stellen.length === 0) return null
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 px-4 py-3 text-sm">
      <span className="text-slate-600">Weder Institut noch Angehörige bekannt?</span>
      <Button variante="zweitrangig" className="px-3 py-1" onClick={() => setOffen('erfragen')}>
        Bestattungsinstitut erfragen …
      </Button>
      <Dialog offen={offen === 'erfragen'} titel="Bestattungsinstitut erfragen" onSchliessen={() => setOffen(null)}>
        <ErfragenFormular auftrag={auftrag} stellen={stellen} onFertig={() => setOffen(null)} />
      </Dialog>
    </div>
  )
}

function ErfragenFormular({ auftrag, stellen, onFertig }: { auftrag: Auftrag; stellen: Organisation[]; onFertig: () => void }) {
  const [stelleId, setStelleId] = useState(stellen[0]?.id ?? '')
  const vorschau = useErmittlungVorschau(auftrag.id, stelleId)
  const senden = useInstitutErfragen()
  return (
    <div className="space-y-4 rounded-xl bg-white p-6 text-sm">
      <h2 className="text-lg font-semibold">Bestattungsinstitut erfragen</h2>
      {stellen.length > 1 && (
        <Auswahl label="Auskunftsstelle" name="stelle" value={stelleId} onChange={(e) => setStelleId(e.target.value)}>
          {stellen.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Auswahl>
      )}
      {vorschau.isLoading && <Laedt />}
      {vorschau.isError && <Hinweis art="fehler">{meldungAus(vorschau.error)}</Hinweis>}
      {vorschau.data && (
        <div className="space-y-2">
          <p className="text-slate-500">
            An <strong className="text-slate-800">{vorschau.data.email}</strong> · Betreff: {vorschau.data.betreff}
          </p>
          <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-4 font-sans text-slate-800">{vorschau.data.text}</pre>
          <p className="text-slate-500">Danach wartet der Auftrag mit einer Wiedervorlage auf die Antwort.</p>
        </div>
      )}
      {senden.isError && <Hinweis art="fehler">{meldungAus(senden.error)}</Hinweis>}
      <div className="flex justify-end gap-3">
        <Button variante="leise" onClick={onFertig}>
          Abbrechen
        </Button>
        <Button
          disabled={!vorschau.data || senden.isPending}
          onClick={() => senden.mutate({ auftragId: auftrag.id, stelleId }, { onSuccess: onFertig })}
        >
          {senden.isPending ? 'Sende …' : 'Anfrage senden'}
        </Button>
      </div>
    </div>
  )
}

function AntwortFormular({ auftrag, onFertig }: { auftrag: Auftrag; onFertig: () => void }) {
  const { data: institute = [] } = useOrganisationen('bestattungsinstitut')
  const [angelegt, setAngelegt] = useState<Organisation[]>([])
  const [ergebnis, setErgebnis] = useState<'institut' | 'keine'>('institut')
  const [institutId, setInstitutId] = useState('')
  const [vermerk, setVermerk] = useState('')
  const [neuAnlegen, setNeuAnlegen] = useState<string | null>(null)
  const erfassen = useInstitutErmittelt()
  return (
    <div className="space-y-4 rounded-xl bg-white p-6 text-sm">
      <h2 className="text-lg font-semibold">Antwort erfassen</h2>
      <label className="flex items-center gap-2">
        <input type="radio" name="ergebnis" checked={ergebnis === 'institut'} onChange={() => setErgebnis('institut')} className="accent-akzent-600" />
        Beauftragt ist folgendes Institut
      </label>
      {ergebnis === 'institut' && (
        <div className="pl-6">
          <InstitutFeld institute={[...institute, ...angelegt]} wert={institutId} onWahl={setInstitutId} onNeu={(name) => setNeuAnlegen(name)} />
          <p className="mt-1 text-slate-500">Die Beauftragung gilt damit als bestätigt; die Rechnung geht an das Institut, sofern es Rechnungen annimmt.</p>
        </div>
      )}
      <label className="flex items-center gap-2">
        <input type="radio" name="ergebnis" checked={ergebnis === 'keine'} onChange={() => setErgebnis('keine')} className="accent-akzent-600" />
        Keine Auskunft – Institut unbekannt
      </label>
      <Feld label="Vermerk (optional)" name="ermittlung_vermerk" maxLength={500} placeholder="z. B. Mail vom 11.12." value={vermerk} onChange={(e) => setVermerk(e.target.value)} />
      {erfassen.isError && <Hinweis art="fehler">{meldungAus(erfassen.error)}</Hinweis>}
      <div className="flex justify-end gap-3">
        <Button variante="leise" onClick={onFertig}>
          Abbrechen
        </Button>
        <Button
          disabled={erfassen.isPending || (ergebnis === 'institut' && !institutId)}
          onClick={() =>
            erfassen.mutate(
              { auftragId: auftrag.id, institutId: ergebnis === 'institut' ? institutId : null, vermerk },
              { onSuccess: onFertig },
            )
          }
        >
          Speichern
        </Button>
      </div>
      <Dialog offen={neuAnlegen !== null} titel="Neues Bestattungsinstitut" onSchliessen={() => setNeuAnlegen(null)}>
        <OrganisationFormular
          titel="Neues Bestattungsinstitut"
          typen={['bestattungsinstitut']}
          vorgaben={{ typ: 'bestattungsinstitut', name: neuAnlegen ?? '' }}
          onFertig={(gespeichert) => {
            setNeuAnlegen(null)
            if (gespeichert) {
              setAngelegt((alt) => [...alt, gespeichert])
              setInstitutId(gespeichert.id)
            }
          }}
        />
      </Dialog>
    </div>
  )
}
