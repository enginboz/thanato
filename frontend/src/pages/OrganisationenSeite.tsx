import { useState } from 'react'
import type { Organisation, OrganisationTyp } from '../api/client'
import { useOrganisationen } from '../api/hooks'
import { Dialog } from '../components/Dialog'
import { OrganisationFormular } from '../components/OrganisationFormular'
import { RECHNUNGSMODUS } from '../lib/empfaenger'
import { ORGANISATION_TYP, kontaktText } from '../lib/organisation'
import { Button, Kontrollkaestchen, Laedt, Seitenkopf } from '../components/ui'

const FILTER: { wert?: OrganisationTyp; text: string }[] = [
  { text: 'Alle' },
  { wert: 'bestattungsinstitut', text: 'Institute' },
  { wert: 'behoerde', text: 'Behörden' },
  { wert: 'betreuung', text: 'Betreuung' },
]

export function OrganisationenSeite() {
  const [alle, setAlle] = useState(false)
  const [typ, setTyp] = useState<OrganisationTyp | undefined>()
  const { data: organisationen, isLoading } = useOrganisationen(typ, alle)
  const [bearbeitet, setBearbeitet] = useState<Organisation | 'neu' | null>(null)

  return (
    <div className="space-y-6">
      <Seitenkopf
        titel="Institute, Behörden & Betreuung"
        unterzeile="Werden über alle Aufträge hinweg wiederverwendet."
        aktion={<Button onClick={() => setBearbeitet('neu')}>Neu anlegen</Button>}
      />

      {/* Als Dialog: Bei langen Listen läge ein Formular oben auf der Seite außer Sicht. */}
      <Dialog
        offen={bearbeitet !== null}
        titel={bearbeitet && bearbeitet !== 'neu' ? `${bearbeitet.name} bearbeiten` : 'Neu anlegen'}
        onSchliessen={() => setBearbeitet(null)}
      >
        {bearbeitet && (
          <OrganisationFormular
            key={bearbeitet === 'neu' ? 'neu' : bearbeitet.id}
            organisation={bearbeitet === 'neu' ? undefined : bearbeitet}
            onFertig={() => setBearbeitet(null)}
          />
        )}
      </Dialog>

      <div className="flex flex-wrap items-center gap-4">
        <div className="flex rounded-lg border border-slate-200 bg-white p-0.5" role="tablist">
          {FILTER.map((f) => (
            <button
              key={f.text}
              role="tab"
              aria-selected={typ === f.wert}
              onClick={() => setTyp(f.wert)}
              className={`rounded-md px-3 py-1.5 text-sm ${typ === f.wert ? 'bg-slate-100 font-medium' : 'text-slate-600 hover:text-slate-900'}`}
            >
              {f.text}
            </button>
          ))}
        </div>
        <Kontrollkaestchen label="Auch deaktivierte anzeigen" checked={alle} onChange={(e) => setAlle(e.target.checked)} />
      </div>

      {isLoading ? (
        <Laedt />
      ) : !organisationen?.length ? (
        <p className="text-sm text-slate-500">Keine Einträge.</p>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Art</th>
                <th className="px-4 py-3 font-medium">Kontakt</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {organisationen.map((o) => (
                <tr key={o.id} className={o.aktiv ? undefined : 'text-slate-400'}>
                  <td className="px-4 py-3 font-medium">
                    {o.name}
                    {o.typ === 'bestattungsinstitut' && (
                      <span className="block text-xs font-normal text-slate-500">Rechnungen: {RECHNUNGSMODUS[o.rechnungsmodus]}</span>
                    )}
                  </td>
                  <td className="px-4 py-3">{ORGANISATION_TYP[o.typ]}</td>
                  <td className="px-4 py-3 text-slate-600">{kontaktText(o)}</td>
                  <td className="px-4 py-3 text-right">
                    <Button variante="leise" className="px-2 py-1" onClick={() => setBearbeitet(o)}>
                      Bearbeiten
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
