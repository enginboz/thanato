import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'

export function Button({
  variante = 'primaer',
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variante?: 'primaer' | 'leise' }) {
  const stil =
    variante === 'primaer'
      ? 'bg-akzent-600 text-white hover:bg-akzent-700 disabled:opacity-60'
      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
  return (
    <button
      className={`inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-akzent-600 ${stil} ${className}`}
      {...rest}
    />
  )
}

export function Feld({
  label,
  fehler,
  hinweis,
  className = '',
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { label: string; fehler?: string; hinweis?: string }) {
  const id = rest.id ?? rest.name
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">
        {label}
        {rest.required && <span className="text-slate-400"> *</span>}
      </label>
      <input
        id={id}
        aria-invalid={fehler ? true : undefined}
        aria-describedby={fehler ? `${id}-fehler` : undefined}
        className={`block w-full rounded-lg border bg-white px-3 py-2 text-sm shadow-xs outline-none transition focus:ring-2 ${
          fehler
            ? 'border-red-400 focus:ring-red-200'
            : 'border-slate-300 focus:border-akzent-600 focus:ring-akzent-50'
        }`}
        {...rest}
      />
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

export function Karte({ titel, beschreibung, children }: { titel: string; beschreibung?: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
      <h2 className="text-base font-semibold">{titel}</h2>
      {beschreibung && <p className="mt-1 text-sm text-slate-500">{beschreibung}</p>}
      <div className="mt-5">{children}</div>
    </section>
  )
}

export function Hinweis({ art, children }: { art: 'fehler' | 'erfolg'; children: ReactNode }) {
  const stil = art === 'fehler' ? 'border-red-200 bg-red-50 text-red-700' : 'border-emerald-200 bg-emerald-50 text-emerald-800'
  return (
    <div role={art === 'fehler' ? 'alert' : 'status'} className={`rounded-lg border px-4 py-3 text-sm ${stil}`}>
      {children}
    </div>
  )
}
