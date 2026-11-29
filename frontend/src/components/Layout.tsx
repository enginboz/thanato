import { Link, Outlet, useLocation } from 'react-router'
import { useIch, useInfo, useLogout } from '../api/hooks'
import { Button } from './ui'

const navigation = [
  { to: '/', label: 'Übersicht', aktiv: (p: string) => p === '/' },
  { to: '/auftraege', label: 'Aufträge', aktiv: (p: string) => p.startsWith('/auftraege') },
  { to: '/versand', label: 'Versand', aktiv: (p: string) => p.startsWith('/versand') },
  { to: '/anfragen', label: 'Anfragen', aktiv: (p: string) => p.startsWith('/anfragen') },
  { to: '/offene-posten', label: 'Offene Posten', aktiv: (p: string) => p.startsWith('/offene-posten') },
  { to: '/organisationen', label: 'Institute & Behörden', aktiv: (p: string) => p.startsWith('/organisationen') },
  { to: '/einstellungen/praxis', label: 'Praxisdaten', aktiv: (p: string) => p.startsWith('/einstellungen') },
]

export function Layout() {
  const { data: ich } = useIch()
  const logout = useLogout()
  const { data: info } = useInfo()
  const { pathname } = useLocation()

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-6 lg:gap-6">
          <span className="flex items-center gap-2 font-semibold">
            <img src="/favicon.svg" alt="" className="h-6 w-6" />
            Thanato
          </span>
          <nav className="-mx-1 flex min-w-0 gap-1 overflow-x-auto px-1">
            {navigation.map((eintrag) => {
              const aktiv = eintrag.aktiv(pathname)
              return (
                <Link
                  key={eintrag.to}
                  to={eintrag.to}
                  aria-current={aktiv ? 'page' : undefined}
                  className={`rounded-md px-3 py-1.5 text-sm whitespace-nowrap ${aktiv ? 'bg-slate-100 font-medium text-slate-900' : 'text-slate-600 hover:text-slate-900'}`}
                >
                  {eintrag.label}
                </Link>
              )
            })}
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-3 text-sm">
            <span className="hidden whitespace-nowrap text-slate-500 xl:inline" title={ich?.mandant.name}>
              {ich?.name}
            </span>
            <Button variante="leise" onClick={() => logout.mutate()}>
              Abmelden
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-10">
        <Outlet />
      </main>
      {info && (
        <footer className="mx-auto w-full max-w-6xl px-6 pb-6 text-xs text-slate-400">
          Thanato {info.version} · freie Software unter der{' '}
          <a href="https://www.gnu.org/licenses/agpl-3.0.html" className="underline hover:text-slate-600">
            AGPL-3.0
          </a>{' '}
          ·{' '}
          <a href={info.quellcode_url} className="underline hover:text-slate-600">
            Quellcode
          </a>
        </footer>
      )}
    </div>
  )
}
