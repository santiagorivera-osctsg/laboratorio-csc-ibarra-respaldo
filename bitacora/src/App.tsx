import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { useStore } from './lib/store'
import Login from './pages/Login'
import AccesoSala from './pages/AccesoSala'
import Inicio from './pages/Inicio'
import Bitacora from './pages/Bitacora'
import RegistrarIncidencia from './pages/RegistrarIncidencia'
import Megafonia from './pages/Megafonia'
import Manual from './pages/Manual'
import Turnos from './pages/Turnos'
import Fallas from './pages/Fallas'
import CatalogoIncidentes from './pages/CatalogoIncidentes'
import MapaCamaras from './pages/MapaCamaras'
import Reportes from './pages/Reportes'
import Catalogos from './pages/Catalogos'

export default function App() {
  const { sesion, nube } = useStore()
  if (nube === 'sin-acceso' || nube === 'cargando' || nube === 'error') return <AccesoSala />
  if (!sesion) return <Login />
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Inicio />} />
        <Route path="bitacora" element={<Bitacora />} />
        <Route path="nuevo" element={<RegistrarIncidencia />} />
        <Route path="megafonia" element={<Megafonia />} />
        <Route path="manual" element={<Manual />} />
        <Route path="mapa" element={<MapaCamaras />} />
        <Route path="turnos" element={<Turnos />} />
        <Route path="fallas" element={<Fallas />} />
        <Route path="catalogo" element={<CatalogoIncidentes />} />
        <Route path="reportes" element={<Reportes />} />
        <Route path="catalogos" element={sesion.rol === 'Evaluador de operaciones' ? <Navigate to="/" /> : <Catalogos />} />
        <Route path="*" element={<Navigate to="/" />} />
      </Route>
    </Routes>
  )
}
