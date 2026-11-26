import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from 'react'
import type { AuftragStatus } from '../api/client'

const eingabeStil = (fehler?: string) =>
  `block w-full rounded-lg border bg-white px-3 py-2 text-sm shadow-xs outline-none transition focus:ring-2 disabled:bg-slate-50 ${
    fehler ? 'border-red-400 focus:ring-red-200' : 'border-slate-300 focus:border-akzent-600 focus:ring-akzent-50'
  }`

export function Button({
  variante = 'primaer',
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variante?: 'primaer' | 'zweitrangig' | 'leise' | 'gefahr' }) {
  const stil = {
    primaer: 'bg-akzent-600 text-white hover:bg-akzent-700',
    zweitrangig: 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50',
    leise: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
    gefahr: 'border border-red-200 bg-white text-red-700 hover:bg-red-50',
  }[variante]
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-akzent-600 disabled:opacity-60 ${stil} ${className}`}
      {...rest}
    />
  )
}

function Rahmen({
  id,
  label,
  fehler,
  hinweis,
  pflicht,
  className = '',
  children,
}: {
  id: string
  label: string
  fehler?: string
  hinweis?: string
  pflicht?: boolean
  className?: string
  children: ReactNode
}) {
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">
        {label}
        {pflicht && <span className="text-slate-400"> *</span>}
      </label>
      {children}
      {fehler ? (
        <p id={`${id}-fehler`} className="mt-1 text-sm text-red-600">
          {fehler}
        </p>
      ) : (
        hinweis && <p className="mt-1 text-sm text-slate-500">{hinweis}</p>
      )}
    </div>
  )
}

type Gemeinsam = { label: string; fehler?: string; hinweis?: string }

export function Feld({ label, fehler, hinweis, className, ...rest }: InputHTMLAttributes<HTMLInputElement> & Gemeinsam) {
  const id = rest.id ?? rest.name ?? label
  return (
    <Rahmen id={id} label={label} fehler={fehler} hinweis={hinweis} pflicht={rest.required} className={className}>
      <input
        id={id}
        aria-invalid={fehler ? true : undefined}
        aria-describedby={fehler ? `${id}-fehler` : undefined}
        className={eingabeStil(fehler)}
        {...rest}
      />
    </Rahmen>
  )
}

export function Auswahl({
  label,
  fehler,
  hinweis,
  className,
  children,
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement> & Gemeinsam) {
  const id = rest.id ?? rest.name ?? label
  return (
    <Rahmen id={id} label={label} fehler={fehler} hinweis={hinweis} pflicht={rest.required} className={className}>
      <select id={id} aria-invalid={fehler ? true : undefined} className={eingabeStil(fehler)} {...rest}>
        {children}
      </select>
    </Rahmen>
  )
}

export function Textbereich({
  label,
  fehler,
  hinweis,
  className,
  ...rest
}: TextareaHTMLAttributes<HTMLTextAreaElement> & Gemeinsam) {
  const id = rest.id ?? rest.name ?? label
  return (
    <Rahmen id={id} label={label} fehler={fehler} hinweis={hinweis} className={className}>
      <textarea id={id} rows={3} className={eingabeStil(fehler)} {...rest} />
    </Rahmen>
  )
}

export function Kontrollkaestchen({
  label,
  hinweis,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hinweis?: string }) {
  const id = rest.id ?? rest.name ?? label
  return (
    <div className="flex gap-3">
      <input id={id} type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-akzent-600" {...rest} />
      <label htmlFor={id} className="text-sm">
        <span className="font-medium text-slate-700">{label}</span>
        {hinweis && <span className="block text-slate-500">{hinweis}</span>}
      </label>
    </div>
  )
}

export function Karte({
  titel,
  beschreibung,
  aktion,
  children,
}: {
  titel: string
  beschreibung?: string
  aktion?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold">{titel}</h2>
          {beschreibung && <p className="mt-1 text-sm text-slate-500">{beschreibung}</p>}
        </div>
        {aktion}
      </div>
      <div className="mt-5">{children}</div>
    </section>
  )
}

export function Hinweis({ art, children }: { art: 'fehler' | 'erfolg' | 'info'; children: ReactNode }) {
  const stil = {
    fehler: 'border-red-200 bg-red-50 text-red-700',
    erfolg: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    info: 'border-amber-200 bg-amber-50 text-amber-800',
  }[art]
  return (
    <div role={art === 'fehler' ? 'alert' : 'status'} className={`rounded-lg border px-4 py-3 text-sm ${stil}`}>
      {children}
    </div>
  )
}

const STATUS: Record<AuftragStatus, { text: string; stil: string }> = {
  erfasst: { text: 'Erfasst', stil: 'bg-slate-100 text-slate-700' },
  abgerechnet: { text: 'Abgerechnet', stil: 'bg-violet-100 text-violet-800' },
  freigegeben: { text: 'Freigegeben', stil: 'bg-sky-100 text-sky-800' },
  versendet: { text: 'Versendet', stil: 'bg-amber-100 text-amber-800' },
  bezahlt: { text: 'Bezahlt', stil: 'bg-emerald-100 text-emerald-800' },
  ausgebucht: { text: 'Ausgebucht', stil: 'bg-rose-100 text-rose-800' },
}

export function StatusAbzeichen({ status }: { status: AuftragStatus }) {
  const { text, stil } = STATUS[status]
  return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${stil}`}>{text}</span>
}

export function Seitenkopf({ titel, unterzeile, aktion }: { titel: ReactNode; unterzeile?: ReactNode; aktion?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{titel}</h1>
        {unterzeile && <p className="mt-1 text-sm text-slate-500">{unterzeile}</p>}
      </div>
      {aktion}
    </div>
  )
}

export function Laedt() {
  return <p className="text-sm text-slate-500">Lädt …</p>
}
