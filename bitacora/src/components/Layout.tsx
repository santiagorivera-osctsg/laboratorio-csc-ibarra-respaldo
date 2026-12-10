import { NavLink, Outlet, Link, useNavigate } from 'react-router-dom'
import { Home, ClipboardList, PlusCircle, Clock, BookOpen, BarChart3, Settings, LogOut, Radio, Map, Megaphone, PanelLeftClose, PanelLeftOpen, HelpCircle, TriangleAlert } from 'lucide-react'
import { useStore } from '../lib/store'
import { useFallas } from '../lib/fallas'
import { useEffect, useState } from 'react'

type Item = { a: string; texto: string; icono: typeof Home; exacto?: boolean; roles?: string[] }

const OPERACION: Item[] = [
  { a: '/', texto: 'Inicio', icono: Home, exacto: true },
  { a: '/nuevo', texto: 'Registrar incidencia', icono: PlusCircle },
  { a: '/megafonia', texto: 'Registro de Megafonía', icono: Megaphone },
  { a: '/bitacora', texto: 'Matriz de incidencias', icono: ClipboardList },
  { a: '/fallas', texto: 'Fallas técnicas', icono: TriangleAlert },
  { a: '/mapa', texto: 'Mapa de cámaras', icono: Map },
  { a: '/turnos', texto: 'Turnos y entrega', icono: Clock },
]
const CONSULTA: Item[] = [
  { a: '/catalogo', texto: 'Catálogo de incidentes', icono: BookOpen },
  { a: '/reportes', texto: 'Reportes e indicadores', icono: BarChart3 },
]
const ADMIN: Item[] = [
  { a: '/catalogos', texto: 'Catálogos', icono: Settings, roles: ['Supervisor', 'Administrador'] },
]

function NavItem({ item, insignia, plegado }: { item: Item; insignia?: number | null; plegado?: boolean }) {
  const Icono = item.icono
  return (
    <NavLink
      to={item.a}
      end={item.exacto}
      title={plegado ? item.texto + (insignia ? ` (${insignia})` : '') : undefined}
      aria-label={plegado ? item.texto : undefined}
      className={({ isActive }) =>
        `relative flex items-center gap-3 rounded-lg py-2 text-sm font-medium transition-colors ${plegado ? 'justify-center px-0' : 'px-3'} ${isActive ? 'bg-accent text-white' : 'text-slate-300 hover:bg-white/10'}`}
    >
      <Icono className="h-4 w-4 shrink-0" />
      {!plegado && <span className="flex-1 truncate">{item.texto}</span>}
      {insignia ? (plegado
        ? <span className="absolute right-1.5 top-1 h-2 w-2 rounded-full bg-amber-400" />
        : <span className="rounded-full bg-white/20 px-1.5 text-[11px] font-bold">{insignia}</span>) : null}
    </NavLink>
  )
}

function Seccion({ titulo, plegado }: { titulo: string; plegado: boolean }) {
  return plegado
    ? <div className="mx-2 mb-2 border-t border-white/10" aria-hidden />
    : <div className="px-3 pb-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">{titulo}</div>
}

/** El menú plegado se recuerda en el navegador */
const CLAVE_MENU = 'csc-ibarra-menu-plegado'
function leerPlegado() { try { return localStorage.getItem(CLAVE_MENU) === '1' } catch { return false } }

function Reloj() {
  const [t, setT] = useState(new Date())
  useEffect(() => { const i = setInterval(() => setT(new Date()), 1000); return () => clearInterval(i) }, [])
  return (
    <span className="font-semibold tabular-nums text-slate-700">
      {t.toLocaleDateString('es-EC', { weekday: 'short', day: '2-digit', month: 'short' })} · {t.toLocaleTimeString('es-EC', { hour12: false })}
    </span>
  )
}

export default function Layout() {
  const { sesion, cerrarSesion, turnoActivo, incidencias, nube } = useStore()
  const nav = useNavigate()
  const fallas = useFallas()
  const fallasActivas = fallas.fallas.filter(f => f.estado !== 'Cerrada').length
  const pendientes = incidencias.filter(e => e.estado !== 'Cerrada').length
  const admin = ADMIN.filter(i => !i.roles || i.roles.includes(sesion?.rol ?? ''))
  const [plegado, setPlegado] = useState(leerPlegado)
  const alternar = () => setPlegado(p => { try { localStorage.setItem(CLAVE_MENU, p ? '0' : '1') } catch { /* noop */ } return !p })
  const BotonMenu = plegado ? PanelLeftOpen : PanelLeftClose
  const textoBoton = plegado ? 'Mostrar menú lateral' : 'Ocultar menú lateral'

  return (
    <div className="flex min-h-screen">
      <aside className={`fixed inset-y-0 left-0 z-20 flex flex-col bg-surface-dark text-slate-200 transition-[width] duration-200 print:hidden ${plegado ? 'w-[68px]' : 'w-64'}`}>
        <Link to="/" title="Inicio" className={`block border-b border-white/10 ${plegado ? 'px-2 py-3' : 'px-5 py-4'}`}>
          <div className={`rounded-lg bg-white ${plegado ? 'px-1 py-1.5' : 'px-3 py-2'}`}>
            <img src="/logo-ibarra.png" alt="Alcaldía de Ibarra" className={`mx-auto w-auto ${plegado ? 'h-6' : 'h-10'}`} />
          </div>
          {!plegado && <>
            <div className="mt-2 text-[11px] font-semibold text-slate-300">Bitácora · Videoevaluación</div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Centro de Seguridad Ciudadana</div>
          </>}
        </Link>
        <nav className={`flex-1 space-y-1 overflow-y-auto py-4 ${plegado ? 'px-2' : 'px-3'}`} aria-label="Menú principal">
          <Seccion titulo="Operación de sala" plegado={plegado} />
          {OPERACION.map(i => <NavItem key={i.a} item={i} plegado={plegado} insignia={i.a === '/bitacora' ? pendientes : i.a === '/fallas' ? fallasActivas : null} />)}
          <div className="pt-5">
            <Seccion titulo="Consulta" plegado={plegado} />
            {CONSULTA.map(i => <NavItem key={i.a} item={i} plegado={plegado} />)}
          </div>
          {admin.length > 0 && (
            <div className="pt-5">
              <Seccion titulo="Administración" plegado={plegado} />
              {admin.map(i => <NavItem key={i.a} item={i} plegado={plegado} />)}
            </div>
          )}
        </nav>
        {/* Manual de usuario: disponible para todos los roles, al pie del menú */}
        <div className={`border-t border-white/10 py-2 ${plegado ? 'px-2' : 'px-3'}`}>
          <NavItem item={{ a: '/manual', texto: 'Manual de usuario', icono: HelpCircle }} plegado={plegado} />
        </div>
        <button type="button" onClick={alternar} aria-expanded={!plegado} aria-label={textoBoton} title={textoBoton}
          className={`flex items-center gap-2 border-t border-white/10 py-3 text-xs font-semibold text-slate-400 transition-colors hover:bg-white/5 hover:text-white ${plegado ? 'justify-center' : 'px-5'}`}>
          <BotonMenu className="h-4 w-4" />{!plegado && 'Ocultar menú'}
        </button>
        {!plegado && <div className="border-t border-white/10 px-5 py-3 text-[11px] text-slate-500"><span className="flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${nube === 'listo' ? 'bg-emerald-400' : 'bg-slate-500'}`} />{nube === 'listo' ? 'Base de datos en línea · en vivo' : 'Modo local (navegador)'}</span>GAD Municipal San Miguel de Ibarra</div>}
      </aside>

      <div className={`print-full flex min-w-0 flex-1 flex-col transition-[margin] duration-200 ${plegado ? 'ml-[68px]' : 'ml-64'}`}>
        <header className="sticky top-0 z-10 flex items-center gap-4 border-b border-slate-200 bg-white px-6 py-3">
          <button type="button" onClick={alternar} className="btn-ghost -ml-2 p-2" aria-label={textoBoton} title={textoBoton}>
            <BotonMenu className="h-5 w-5" />
          </button>
          <div className="flex items-center gap-2 text-sm">
            <Radio className={`h-4 w-4 ${turnoActivo ? 'text-emerald-600' : 'text-slate-400'}`} />
            {turnoActivo
              ? <span className="text-slate-600">Turno <b className="text-slate-800">{turnoActivo.nombre}</b> abierto · {turnoActivo.supervisor}</span>
              : <Link to="/turnos" className="font-semibold text-primary hover:underline">Sin turno abierto — abrir turno</Link>}
          </div>
          <div className="ml-auto flex items-center gap-4 text-sm">
            <Reloj />
            <Link to="/manual" className="btn-ghost p-2" aria-label="Manual de usuario" title="Manual de usuario"><HelpCircle className="h-5 w-5" /></Link>
            <span className="hidden h-6 w-px bg-slate-200 md:block" />
            <div className="hidden text-right leading-tight md:block">
              <div className="font-semibold text-slate-800">{sesion?.usuario}</div>
              <div className="text-[11px] uppercase tracking-wide text-slate-500">{sesion?.rol}</div>
            </div>
            <button type="button" className="btn-ghost" onClick={() => { cerrarSesion(); nav('/') }} aria-label="Cerrar sesión">
              <LogOut className="h-4 w-4" /> Salir
            </button>
          </div>
        </header>
        <main className="flex-1 p-6">
          <Outlet context={fallas} />
        </main>
      </div>
    </div>
  )
}
