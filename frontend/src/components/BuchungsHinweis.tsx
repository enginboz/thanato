import { useErneutBuchen, useFehlgeschlageneBuchungen } from '../api/hooks'
import { Button } from './ui'

/** Zahlungen, deren Buchung in Actual fehlgeschlagen ist – mit „Erneut buchen“. */
export function BuchungsHinweis() {
  const { data: fehlgeschlagen } = useFehlgeschlageneBuchungen()
  const erneut = useErneutBuchen()
  if (!fehlgeschlagen?.length) return null
  const gruende = [...new Set(fehlgeschlagen.map((z) => z.buchung_fehler).filter(Boolean))]
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <strong>
          {fehlgeschlagen.length === 1 ? '1 Zahlung konnte' : `${fehlgeschlagen.length} Zahlungen konnten`} nicht in Actual gebucht werden
        </strong>
        <Button variante="zweitrangig" className="px-3 py-1" disabled={erneut.isPending} onClick={() => erneut.mutate()}>
          Erneut buchen
        </Button>
      </div>
      <ul className="mt-1 list-disc pl-5">
        {gruende.map((g) => (
          <li key={g}>{g}</li>
        ))}
      </ul>
      {erneut.isSuccess && <p className="mt-1 text-red-700">{erneut.data} Der Worker bucht in Kürze.</p>}
    </div>
  )
}
