import { NavLink } from 'react-router-dom'
import { ClipboardPlus, Megaphone } from 'lucide-react'

/** Pestañas del registro: incidencia (FORMULARIO de la MATRIZ) o Registro de Megafonía (Alerta de Prevención) */
export default function PestanasRegistro() {
  const cls = ({ isActive }: { isActive: boolean }) =>
    `inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors ${isActive ? 'border-primary text-primary' : 'border-transparent text-slate-500 hover:text-slate-800'}`
  return (
    <nav className="mb-5 flex gap-1 border-b border-slate-200" aria-label="Tipo de registro">
      <NavLink to="/nuevo" className={cls}><ClipboardPlus className="h-4 w-4" />Registrar incidencia</NavLink>
      <NavLink to="/megafonia" className={cls}><Megaphone className="h-4 w-4" />Registro de Megafonía<span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-amber-800">Alerta de prevención</span></NavLink>
    </nav>
  )
}
