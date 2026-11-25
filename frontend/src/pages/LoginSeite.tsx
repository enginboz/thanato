import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router'
import { useIch, useLogin } from '../api/hooks'
import { meldungAus } from '../lib/fehler'
import { Button, Feld, Hinweis } from '../components/ui'

export function LoginSeite() {
  const { data: ich } = useIch()
  const login = useLogin()
  const [email, setEmail] = useState('')
  const [passwort, setPasswort] = useState('')

  if (ich) return <Navigate to="/" replace />

  function absenden(e: FormEvent) {
    e.preventDefault()
    login.mutate({ email, passwort })
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-6">
      <form onSubmit={absenden} className="w-full max-w-sm space-y-5 rounded-xl border border-slate-200 bg-white p-8 shadow-xs">
        <div className="flex items-center gap-3">
          <img src="/favicon.svg" alt="" className="h-9 w-9" />
          <div>
            <h1 className="text-lg font-semibold">Thanato</h1>
            <p className="text-sm text-slate-500">Abrechnung ärztlicher Leichenschauen</p>
          </div>
        </div>
        {login.isError && <Hinweis art="fehler">{meldungAus(login.error, 'Anmeldung fehlgeschlagen')}</Hinweis>}
        <Feld label="E-Mail" name="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Feld label="Passwort" name="passwort" type="password" autoComplete="current-password" required value={passwort} onChange={(e) => setPasswort(e.target.value)} />
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {login.isPending ? 'Anmelden …' : 'Anmelden'}
        </Button>
      </form>
    </div>
  )
}
