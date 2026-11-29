import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router'
import { useIch } from './api/hooks'
import { Layout } from './components/Layout'
import { LoginSeite } from './pages/LoginSeite'
import { StammdatenSeite } from './pages/StammdatenSeite'
import { AuftraegeSeite } from './pages/AuftraegeSeite'
import { StartSeite } from './pages/StartSeite'
import { AuftragDetailSeite } from './pages/AuftragDetailSeite'
import { AuftragFormularSeite } from './pages/AuftragFormularSeite'
import { AnfragenSeite } from './pages/AnfragenSeite'
import { KontoauszugSeite } from './pages/KontoauszugSeite'
import { OffenePostenSeite } from './pages/OffenePostenSeite'
import { OrganisationenSeite } from './pages/OrganisationenSeite'
import { VersandSeite } from './pages/VersandSeite'

function NurAngemeldet() {
  const { data: ich, isLoading } = useIch()
  if (isLoading) return null
  return ich ? <Outlet /> : <Navigate to="/login" replace />
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginSeite />} />
        <Route element={<NurAngemeldet />}>
          <Route element={<Layout />}>
            <Route index element={<StartSeite />} />
            <Route path="auftraege" element={<AuftraegeSeite />} />
            <Route path="auftraege/neu" element={<AuftragFormularSeite />} />
            <Route path="auftraege/:id" element={<AuftragDetailSeite />} />
            <Route path="auftraege/:id/bearbeiten" element={<AuftragFormularSeite />} />
            <Route path="organisationen" element={<OrganisationenSeite />} />
            <Route path="versand" element={<VersandSeite />} />
            <Route path="offene-posten" element={<OffenePostenSeite />} />
            <Route path="anfragen" element={<AnfragenSeite />} />
            <Route path="offene-posten/kontoauszug" element={<KontoauszugSeite />} />
            <Route path="einstellungen/praxis" element={<StammdatenSeite />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
