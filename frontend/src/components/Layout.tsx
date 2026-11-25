import { NavLink, Outlet } from 'react-router'
import { useIch, useLogout } from '../api/hooks'
import { Button } from './ui'

const navigation = [
  { to: '/', label: 'Übersicht', end: true },
  { to: '/einstellungen/praxis', label: 'Praxisdaten', end: false },
]

export function Layout() {
  const { data: ich } = useIch()
  const logout = useLogout()

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-14 max-w-5xl items-center gap-8 px-6">
          <span className="flex items-center gap-2 font-semibold">
            <img src="/favicon.svg" alt="" className="h-6 w-6" />
            Thanato
          </span>
          <nav className="flex gap-1">
            {navigation.map((eintrag) => (
              <NavLink
                key={eintrag.to}
                to={eintrag.to}
                end={eintrag.end}
                className={({ isActive }) =>
                  `rounded-md px-3 py-1.5 text-sm ${isActive ? 'bg-slate-100 font-medium text-slate-900' : 'text-slate-600 hover:text-slate-900'}`
                }
              >
                {eintrag.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="text-slate-500">
              {ich?.name} · {ich?.mandant.name}
            </span>
            <Button variante="leise" onClick={() => logout.mutate()}>
              Abmelden
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">
        <Outlet />
      </main>
    </div>
  )
}
