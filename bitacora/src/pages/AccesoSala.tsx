import { useState } from 'react'
import { Lock, Loader2, RefreshCw } from 'lucide-react'
import { useStore } from '../lib/store'

function Marco({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg-light)] p-6">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-xl">
        <div className="mb-6 flex items-center gap-3">
          <img src="/logo-ibarra.png" alt="Alcaldía de Ibarra" className="h-10 w-auto" />
          <div className="leading-tight"><div className="text-sm font-bold text-slate-800">Bitácora · Videoevaluación</div><div className="text-[11px] uppercase tracking-wider text-slate-500">Centro de Seguridad Ciudadana</div></div>
        </div>
        {children}
      </div>
    </div>
  )
}

/** Acceso de la sala a la base de datos (Supabase Auth). Después se elige el evaluador / supervisor. */
export default function AccesoSala() {
  const { nube, errorNube, accesoSala } = useStore()
  const [email, setEmail] = useState('')
  const [clave, setClave] = useState('')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  if (nube === 'cargando') return <Marco><p className="flex items-center gap-2 text-sm text-slate-600"><Loader2 className="h-4 w-4 animate-spin" /> Cargando la bitácora desde la base de datos…</p></Marco>
  if (nube === 'error') return (
    <Marco>
      <p className="text-sm font-semibold text-primary">No se pudo leer la base de datos.</p>
      <p className="mt-1 break-words text-xs text-slate-500">{errorNube}</p>
      <button type="button" className="btn-primary mt-4" onClick={() => location.reload()}><RefreshCw className="h-4 w-4" /> Reintentar</button>
    </Marco>
  )

  return (
    <Marco>
      <form className="space-y-4" onSubmit={async e => { e.preventDefault(); setEnviando(true); setError((await accesoSala(email.includes('@') ? email.trim() : `${email.trim().toLowerCase()}@cesc-ibarra.local`, clave)) ?? ''); setEnviando(false) }}>
        <div>
          <div className="section-title">Acceso de sala</div>
          <h1 className="mt-1 text-lg font-bold text-slate-900">Ingrese con la cuenta del centro de monitoreo</h1>
        </div>
        <label className="block"><span className="label">Usuario</span><input type="text" autoComplete="username" autoCapitalize="none" required className="input" placeholder="usuario o correo" value={email} onChange={e => setEmail(e.target.value)} /></label>
        <label className="block"><span className="label">Clave</span><input type="password" autoComplete="current-password" required className="input" value={clave} onChange={e => setClave(e.target.value)} /></label>
        {error && <p className="text-sm font-semibold text-primary" role="alert">{error}</p>}
        <button type="submit" className="btn-primary w-full py-2.5" disabled={enviando}>{enviando ? <Loader2 className="h-4 w-4 animate-spin" /> : <Lock className="h-4 w-4" />} Ingresar</button>
        <p className="text-[11px] text-slate-400">Uso restringido al personal del centro de monitoreo · GAD Municipal San Miguel de Ibarra</p>
      </form>
    </Marco>
  )
}
