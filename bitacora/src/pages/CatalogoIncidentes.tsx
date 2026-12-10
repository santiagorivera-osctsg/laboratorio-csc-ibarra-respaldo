import { useMemo, useState } from 'react'
import { Search } from 'lucide-react'
import { CATALOGO, ORDEN_ALERTA, SERVICIOS } from '../lib/matriz'
import { EVIDENCIAS } from '../lib/seed'
import { AlertaTag, PageHeader } from '../components/ui'

export default function CatalogoIncidentes() {
  const [q, setQ] = useState('')
  const [n1, setN1] = useState('Todos')
  const [alerta, setAlerta] = useState('Todas')
  const [captura, setCaptura] = useState('Todas')
  const rows = useMemo(() => CATALOGO.filter(c =>
    (n1 === 'Todos' || c.n1 === n1) && (alerta === 'Todas' || c.alerta === alerta) && (captura === 'Todas' || c.captura === captura)
    && (!q.trim() || `${c.id} ${c.n2} ${c.n3}`.toLowerCase().includes(q.trim().toLowerCase()))), [q, n1, alerta, captura])
  const porServicio = SERVICIOS.map(s => [s, CATALOGO.filter(c => c.n1 === s).length] as const)

  return (
    <div className="space-y-6">
      <PageHeader kicker="Listado de incidentes atado a Tipos de captura · 15/09/2026" titulo="Catálogo de incidentes" />

      <section className="rounded-2xl bg-surface-dark px-8 py-7 text-white">
        <h2 className="text-2xl font-bold">{CATALOGO.length} clasificaciones · {SERVICIOS.length} servicios</h2>
        <p className="mt-2 max-w-4xl text-sm text-slate-300">Cada incidencia se tipifica con Nivel 1 → Nivel 2 → Nivel 3. El catálogo fija la captura permitida (T1 o T2/T3) y la alerta; el evaluador elige el tipo aplicado dentro de lo permitido. La alerta se consulta del catálogo: no es una decisión clínica ni una regla nueva de priorización.</p>
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-7">
          {porServicio.map(([s, n]) => <button key={s} type="button" onClick={() => setN1(s)} className="rounded-xl bg-white/5 p-3 text-left ring-1 ring-white/10 hover:bg-white/10"><div className="text-[10px] font-bold uppercase leading-tight tracking-wider text-slate-400">{s}</div><div className="mt-1 text-xl font-bold">{n}</div></button>)}
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        <div className="card text-sm"><div className="section-title mb-2">Reglas de captura</div><p className="text-slate-600">Captura <b>T1</b>: solo tipo T1. Captura <b>T2/T3</b>: tipo T2 o T3. Al cambiar un nivel se limpian los inferiores. Sin nivel 3 en el origen aparece «Sin desglose (nivel 2)».</p></div>
        <div className="card text-sm"><div className="section-title mb-2">Excepciones</div><p className="text-slate-600">Sin alerta en CAT-272 (Paro respiratorio), CAT-371 (Evaluación de daños a infraestructura) y CAT-540 (Libadores - GAD): se registra «Sin alerta en catálogo», sin inventar un color. CAT-019 exige confirmar el criterio autolítico. «Rojo» y «Roja» se conservan como en el catálogo.</p></div>
        <div className="card text-sm"><div className="section-title mb-2">Registro y seguimiento</div><p className="text-slate-600">Obligatorio: fecha, hora, estación, evaluador, cámara, latitud, longitud y verificada = Sí. Evidencia opcional (nombre y ubicación juntos). No se repite fecha+hora+estación+cámara+clasificación. Estados: Abierta, En gestión, Cerrada; el tiempo se mide desde el incidente.</p></div>
      </section>

      <section className="card grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="block sm:col-span-2 lg:col-span-1"><span className="label">Buscar</span>
          <div className="relative"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" /><input className="input pl-9" value={q} onChange={e => setQ(e.target.value)} placeholder="CAT, categoría, clasificación…" /></div>
        </label>
        <label className="block"><span className="label">Servicio</span><select className="input" value={n1} onChange={e => setN1(e.target.value)}><option>Todos</option>{SERVICIOS.map(s => <option key={s}>{s}</option>)}</select></label>
        <label className="block"><span className="label">Alerta</span><select className="input" value={alerta} onChange={e => setAlerta(e.target.value)}><option>Todas</option>{ORDEN_ALERTA.map(s => <option key={s}>{s}</option>)}</select></label>
        <label className="block"><span className="label">Captura</span><select className="input" value={captura} onChange={e => setCaptura(e.target.value)}><option>Todas</option><option>T1</option><option>T2/T3</option></select></label>
      </section>

      <section className="card p-0">
        <div className="border-b border-slate-100 px-5 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500">{rows.length} clasificaciones</div>
        <div className="max-h-[70vh] overflow-auto">
          <table className="w-full min-w-[900px]">
            <thead className="sticky top-0 bg-slate-50"><tr><th className="th">ID</th><th className="th">Nivel 1</th><th className="th">Nivel 2</th><th className="th">Nivel 3</th><th className="th">Captura</th><th className="th">Alerta</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map(c => (
                <tr key={c.id}><td className="td font-mono text-xs">{c.id}</td><td className="td text-xs text-slate-500">{c.n1}</td><td className="td font-semibold">{c.n2}</td><td className="td">{c.n3}</td><td className="td font-bold">{c.captura}</td><td className="td"><AlertaTag a={c.alerta} corto /></td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card text-xs text-slate-500">
        <div className="section-title mb-2">Créditos de las fotografías de demostración</div>
        <p className="mb-2">Las capturas de ejemplo son fotografías reales de Ibarra publicadas en Wikimedia Commons, usadas como ilustración (no son grabaciones del VMS). Se adaptaron a 1280×720 con menor saturación.</p>
        <ul className="grid gap-1 md:grid-cols-2">
          {[...new Map(EVIDENCIAS.map(e => [e.autor + e.licencia, e])).values()].map(e => (
            <li key={e.archivo}>{e.autor} · {e.licencia} · <a href={e.fuente} target="_blank" rel="noreferrer">Wikimedia Commons</a></li>
          ))}
        </ul>
      </section>
    </div>
  )
}
