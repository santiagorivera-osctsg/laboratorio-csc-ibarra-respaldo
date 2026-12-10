import { useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { useStore } from '../lib/store'

export default function Login() {
  const { catalogos, iniciarSesion, nube, salirSala } = useStore()
  const [usuario, setUsuario] = useState(catalogos.usuarios.some(u => u.nombre === 'Usuario genérico') ? 'Usuario genérico' : catalogos.usuarios[0]?.nombre ?? '')
  const rol = catalogos.usuarios.find(u => u.nombre === usuario)?.rol ?? 'Evaluador de operaciones'
  const grupos = ['Evaluador de operaciones', 'Supervisor', 'Administrador'] as const

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg-light)] p-6">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-2xl bg-white shadow-xl md:grid-cols-2">
        <div className="relative overflow-hidden bg-gradient-to-br from-primary to-primary-deep p-8 text-white md:p-10">
          <div className="inline-block rounded-lg bg-white px-3 py-2"><img src="/logo-ibarra.png" alt="Alcaldía de Ibarra" className="h-10 w-auto" /></div>
          <h1 className="mt-8 text-3xl font-bold leading-tight">Bitácora de incidencias · Videoevaluación</h1>
          <p className="mt-2 text-sm font-semibold uppercase tracking-wider text-red-100">Centro de Seguridad Ciudadana de Ibarra</p>
          <p className="mt-6 text-sm leading-relaxed text-red-50">Registro de incidencias con el catálogo oficial de 554 clasificaciones, tipo de captura, alerta, cámara georreferenciada con ángulo, evidencia y cierre.</p>
          <ShieldCheck className="absolute -bottom-6 -right-6 h-40 w-40 text-white/10" aria-hidden="true" />
        </div>
        <form className="flex flex-col justify-center gap-5 p-8 md:p-10" onSubmit={e => { e.preventDefault(); if (usuario) iniciarSesion({ usuario, rol }) }}>
          <div>
            <div className="section-title">Ingreso a sala</div>
            <h2 className="mt-1 text-xl font-bold text-slate-900">Identifíquese para iniciar</h2>
          </div>
          <label className="block">
            <span className="label">Usuario</span>
            <select className="input" value={usuario} onChange={e => setUsuario(e.target.value)}>
              {grupos.map(g => <optgroup key={g} label={g}>{catalogos.usuarios.filter(u => u.rol === g).map(u => <option key={u.nombre} value={u.nombre}>{u.nombre}</option>)}</optgroup>)}
            </select>
          </label>
          <div className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600">
            Rol: <b className="text-slate-800">{rol}</b>
            <span className="mt-1 block text-xs text-slate-500">Un solo evaluador por estación. Los supervisores abren/cierran turnos, borran registros y administran catálogos.</span>
          </div>
          <button type="submit" className="btn-primary py-2.5">Ingresar</button>
          <p className="text-[11px] text-slate-400">Uso restringido al personal del centro de monitoreo · GAD Municipal San Miguel de Ibarra</p>
          {nube === 'listo' && <button type="button" className="self-start text-xs font-semibold text-slate-500 hover:text-primary" onClick={() => salirSala()}>Cerrar el acceso de sala en este equipo</button>}
        </form>
      </div>
    </div>
  )
}
