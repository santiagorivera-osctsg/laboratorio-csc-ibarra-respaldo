import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, PlusCircle, Search } from 'lucide-react'
import { useStore } from '../lib/store'
import { ORDEN_ALERTA, SERVICIOS } from '../lib/matriz'
import { exportarCSV, fmtMin, indicadores } from '../lib/utils'
import { Kpi, PageHeader } from '../components/ui'
import IncidenciaDrawer from '../components/IncidenciaDrawer'
import { CeldasMatriz, EncabezadoMatriz } from '../components/FilaMatriz'

const VACIO = { q: '', servicio: 'Todos', alerta: 'Todas', estado: 'Todos', tipo: 'Todos', estacion: 'Todas', evaluador: 'Todos', zona: 'Todas', camara: 'Todas', origen: 'Todos', desde: '', hasta: '' }

export default function Bitacora() {
  const { incidencias } = useStore()
  const [f, setF] = useState(VACIO)
  const [sel, setSel] = useState<string | null>(null)
  const [limite, setLimite] = useState(60)
  const set = (k: keyof typeof VACIO) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => { setF({ ...f, [k]: e.target.value }); setLimite(60) }
  const uniq = (fn: (e: typeof incidencias[number]) => string) => [...new Set(incidencias.map(fn))].sort()

  const rows = useMemo(() => incidencias.filter(e => {
    const q = f.q.trim().toLowerCase()
    return (f.servicio === 'Todos' || e.n1 === f.servicio)
      && (f.alerta === 'Todas' || e.alerta === f.alerta)
      && (f.estado === 'Todos' || e.estado === f.estado)
      && (f.tipo === 'Todos' || e.tipoAplicado === f.tipo)
      && (f.estacion === 'Todas' || e.estacion === f.estacion)
      && (f.evaluador === 'Todos' || e.evaluador === f.evaluador)
      && (f.zona === 'Todas' || e.zona === f.zona)
      && (f.camara === 'Todas' || e.camara === f.camara)
      && (f.origen === 'Todos' || (f.origen === 'Sintético') === !!e.sintetico)
      && (!f.desde || e.fecha >= f.desde) && (!f.hasta || e.fecha <= f.hasta)
      && (!q || [e.id, e.idCatalogo, e.n2, e.n3, e.observaciones, e.camara].join(' ').toLowerCase().includes(q))
  }), [incidencias, f])

  const k = indicadores(rows)
  const inc = incidencias.find(e => e.id === sel)
  const sl = (key: keyof typeof VACIO, label: string, opts: string[]) => (
    <label className="block"><span className="label">{label}</span><select className="input" value={f[key]} onChange={set(key)}>{opts.map(o => <option key={o}>{o}</option>)}</select></label>
  )
  const zonas = uniq(e => e.zona)

  return (
    <div>
      <PageHeader kicker="RegistroIncidencias · MATRIZ" titulo="Matriz de incidencias">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{rows.length} de {incidencias.length} registros</span>
        <button type="button" className="btn-secondary" onClick={() => setF(VACIO)}>Limpiar filtros</button>
        <button type="button" className="btn-secondary" onClick={() => exportarCSV(rows)}><Download className="h-4 w-4" /> CSV matriz</button>
        <Link to="/nuevo" className="btn-primary"><PlusCircle className="h-4 w-4" /> Registrar incidencia</Link>
      </PageHeader>

      <section className="card mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-6">
        <label className="block sm:col-span-2 lg:col-span-4 xl:col-span-6">
          <span className="label">Buscar</span>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="ID, CAT, clasificación, cámara, hechos observados…" value={f.q} onChange={set('q')} />
          </div>
        </label>
        {sl('servicio', 'Servicio (Nivel 1)', ['Todos', ...SERVICIOS])}
        {sl('alerta', 'Alerta', ['Todas', ...ORDEN_ALERTA])}
        {sl('estado', 'Estado', ['Todos', 'Abierta', 'En gestión', 'Cerrada'])}
        {sl('tipo', 'Tipo aplicado', ['Todos', 'T1', 'T2', 'T3'])}
        {sl('estacion', 'Estación', ['Todas', ...uniq(e => e.estacion)])}
        {sl('evaluador', 'Evaluador', ['Todos', ...uniq(e => e.evaluador)])}
        {sl('zona', 'Zona', ['Todas', ...zonas])}
        {sl('camara', 'Cámara', ['Todas', ...uniq(e => e.camara).filter(c => f.zona === 'Todas' || incidencias.some(i => i.camara === c && i.zona === f.zona))])}
        {sl('origen', 'Origen del dato', ['Todos', 'Real', 'Sintético'])}
        <label className="block"><span className="label">Desde</span><input type="date" className="input" value={f.desde} onChange={set('desde')} /></label>
        <label className="block"><span className="label">Hasta</span><input type="date" className="input" value={f.hasta} onChange={set('hasta')} /></label>
      </section>

      <section className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Incidencias en vista" valor={k.total} nota="Según filtros aplicados" />
        <Kpi label="Abiertas" valor={k.abiertas} />
        <Kpi label="En gestión" valor={k.enGestion} />
        <Kpi label="Cerradas" valor={k.cerradas} />
        <Kpi label="Alerta roja" valor={k.rojas} nota="Rojo / Roja" destacado />
        <Kpi label="Tiempo hasta cierre" valor={fmtMin(k.promCierre)} nota={`Mediana ${fmtMin(k.medCierre)}`} />
      </section>

      <section className="card p-0">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-700">Incidencias registradas</h2>
          <span className="text-xs text-slate-500">Clic en una fila para ver detalle, evidencia, cámara y cierre</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1200px]">
            <thead className="bg-slate-50">
              <EncabezadoMatriz />
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.slice(0, limite).map(e => (
                <tr key={e.id} onClick={() => setSel(e.id)} className={`cursor-pointer hover:bg-primary-soft/50 ${sel === e.id ? 'bg-primary-soft' : ''}`}>
                  <CeldasMatriz e={e} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {rows.length === 0 && <p className="px-5 py-6 text-sm text-slate-500">Ningún registro coincide con los filtros aplicados.</p>}
        {rows.length > limite && <div className="border-t border-slate-100 px-5 py-3 text-center"><button type="button" className="btn-secondary" onClick={() => setLimite(limite + 100)}>Mostrar más ({rows.length - limite} restantes)</button></div>}
      </section>
      {inc && <IncidenciaDrawer inc={inc} onClose={() => setSel(null)} />}
    </div>
  )
}
