import { useState } from 'react'
import type { Organisation } from '../api/client'
import { useOrganisationen } from '../api/hooks'
import { OrganisationFormular } from '../components/OrganisationFormular'
import { RECHNUNGSMODUS } from '../lib/empfaenger'
import { Button, Kontrollkaestchen, Laedt, Seitenkopf } from '../components/ui'

const TYP = { bestattungsinstitut: 'Bestattungsinstitut', behoerde: 'Behörde' } as const

export function OrganisationenSeite() {
  const [alle, setAlle] = useState(false)
  const { data: organisationen, isLoading } = useOrganisationen(undefined, alle)
  const [bearbeitet, setBearbeitet] = useState<Organisation | 'neu' | null>(null)

  return (
    <div className="space-y-6">
      <Seitenkopf
        titel="Institute & Behörden"
        unterzeile="Werden über alle Aufträge hinweg wiederverwendet."
        aktion={!bearbeitet && <Button onClick={() => setBearbeitet('neu')}>Neu anlegen</Button>}
      />

      {bearbeitet && (
        <OrganisationFormular
          key={bearbeitet === 'neu' ? 'neu' : bearbeitet.id}
          organisation={bearbeitet === 'neu' ? undefined : bearbeitet}
          onFertig={() => setBearbeitet(null)}
        />
      )}

      <Kontrollkaestchen label="Auch deaktivierte anzeigen" checked={alle} onChange={(e) => setAlle(e.target.checked)} />

      {isLoading ? (
        <Laedt />
      ) : !organisationen?.length ? (
        <p className="text-sm text-slate-500">Noch keine Institute oder Behörden angelegt.</p>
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
                  <td className="px-4 py-3">{TYP[o.typ]}</td>
                  <td className="px-4 py-3 text-slate-600">
                    {[o.strasse && `${o.strasse} ${o.hausnummer}, ${o.plz} ${o.ort}`, o.email].filter(Boolean).join(' · ') || '–'}
                  </td>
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
