import { Link } from 'react-router'
import { useIch, useStammdaten } from '../api/hooks'
import { Karte } from '../components/ui'

export function StartSeite() {
  const { data: ich } = useIch()
  const { data: stammdaten, isLoading } = useStammdaten()

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Guten Tag, {ich?.name}</h1>
      {!isLoading && !stammdaten && (
        <Karte titel="Praxisdaten fehlen" beschreibung="Ohne Praxisdaten können noch keine Rechnungen erstellt werden.">
          <Link to="/einstellungen/praxis" className="text-sm font-medium text-akzent-700 hover:underline">
            Jetzt Praxisdaten hinterlegen →
          </Link>
        </Karte>
      )}
      <Karte titel="Aufträge" beschreibung="Erfassung und Rechnungsstellung folgen in Stufe 1.">
        <p className="text-sm text-slate-500">Noch keine Aufträge.</p>
      </Karte>
    </div>
  )
}
