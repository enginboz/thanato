import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router'
import { useIch } from './api/hooks'
import { Layout } from './components/Layout'
import { LoginSeite } from './pages/LoginSeite'
import { StammdatenSeite } from './pages/StammdatenSeite'
import { StartSeite } from './pages/StartSeite'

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
            <Route path="einstellungen/praxis" element={<StammdatenSeite />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
