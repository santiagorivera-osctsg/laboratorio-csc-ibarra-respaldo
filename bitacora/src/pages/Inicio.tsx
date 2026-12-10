import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { PlusCircle, ClipboardList, AlertTriangle, Map, Megaphone, CheckCircle2, XCircle } from 'lucide-react'
import { useStore } from '../lib/store'
import { colorAlertaHex, nombreClasif } from '../lib/matriz'
import { contarAlertas, contarPor, fmtMin, hoyISO, indicadores } from '../lib/utils'
import { AlertaTag, Barra, EstadoBadge } from '../components/ui'
import IncidenciaDrawer from '../components/IncidenciaDrawer'
import EvidenciaFrame from '../components/EvidenciaFrame'

/** Indicador compacto dentro de la franja de KPIs */
function Dato({ label, valor, nota, tono }: { label: string; valor: ReactNode; nota?: string; tono?: 'rojo' | 'ambar' }) {
  return (
    <div className={`min-w-0 px-4 py-3 ${tono === 'rojo' ? 'bg-primary-soft' : tono === 'ambar' ? 'bg-amber-50' : ''}`}>
      <div className="truncate text-[11px] font-bold uppercase tracking-wider text-slate-500">{label}</div>
      <div className={`mt-1 whitespace-nowrap text-2xl font-bold tabular-nums ${tono === 'rojo' ? 'text-primary' : 'text-slate-900'}`}>{valor}</div>
      {nota && <div className="truncate text-[11px] text-slate-500" title={nota}>{nota}</div>}
    </div>
  )
}

export default function Inicio() {
  const { incidencias, megafonia, turnoActivo, turnos, sesion } = useStore()
  const [sel, setSel] = useState<string | null>(null)
  const turnoRef = turnoActivo ?? turnos[0] ?? null
  const rows = turnoRef ? incidencias.filter(e => e.turnoId === turnoRef.id) : incidencias.filter(e => e.fecha === hoyISO())
  const megTurno = turnoRef ? megafonia.filter(m => m.turnoId === turnoRef.id) : megafonia.filter(m => m.fecha === hoyISO())
  const k = indicadores(rows)
  const pendientes = incidencias.filter(e => e.estado !== 'Cerrada')
  const alertas = contarAlertas(rows)
  const porServicio = contarPor(rows, e => e.n1)
  const ultima = incidencias.find(e => e.evidenciaImg)
  const inc = incidencias.find(e => e.id === sel)

  return (
    <div className="space-y-5">
      {/* ── Encabezado compacto ── */}
      <section className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-primary to-primary-deep p-5 text-white md:p-6">
        <div className="grid items-center gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-red-200">Bienvenido, {sesion?.usuario}</div>
            <h1 className="mt-1 text-2xl font-bold leading-tight md:text-3xl">Registro de incidencias · Videoevaluación CESC Ibarra</h1>
            <p className="mt-2 max-w-3xl text-sm text-red-50">
              Catálogo oficial de 554 clasificaciones, captura T1/T2/T3, cámara georreferenciada con barrio y zona, evidencia, cierre y alertas de prevención por megafonía.
              {turnoActivo ? <> Turno <b>{turnoActivo.nombre}</b> en curso.</> : <> Sin turno abierto.</>}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link to="/nuevo" className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-primary hover:bg-red-50"><PlusCircle className="h-4 w-4" /> Registrar incidencia</Link>
              <Link to="/megafonia" className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-4 py-2 text-sm font-semibold text-white ring-1 ring-white/30 hover:bg-white/20"><Megaphone className="h-4 w-4" /> Registro de Megafonía</Link>
              <Link to="/bitacora" className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-4 py-2 text-sm font-semibold text-white ring-1 ring-white/30 hover:bg-white/20"><ClipboardList className="h-4 w-4" /> Matriz</Link>
              <Link to="/mapa" className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-4 py-2 text-sm font-semibold text-white ring-1 ring-white/30 hover:bg-white/20"><Map className="h-4 w-4" /> Mapa</Link>
            </div>
          </div>
          {ultima && (
            <button type="button" className="hidden text-left lg:block" onClick={() => setSel(ultima.id)} aria-label="Ver la última incidencia con evidencia">
              <EvidenciaFrame src={ultima.evidenciaImg} camara={ultima.camara} zona={ultima.zona} fecha={ultima.fecha} hora={ultima.hora} azimut={ultima.azimut} className="[&_p]:text-red-100" />
            </button>
          )}
        </div>
      </section>

      {/* ── Indicadores del turno en una franja ── */}
      <section className="card grid grid-cols-2 divide-slate-100 overflow-hidden p-0 sm:grid-cols-4 sm:divide-x xl:grid-cols-7">
        <Dato label="Incidencias" valor={k.total} nota={turnoRef ? `Turno ${turnoRef.nombre}` : 'Hoy'} />
        <Dato label="Abiertas" valor={k.abiertas} />
        <Dato label="En gestión" valor={k.enGestion} />
        <Dato label="Cerradas" valor={k.cerradas} />
        <Dato label="Alerta roja" valor={k.rojas} tono="rojo" />
        <Dato label="Cierre prom." valor={fmtMin(k.promCierre)} nota={`Mediana ${fmtMin(k.medCierre)} · ${k.pctEvidencia} con evidencia`} />
        <Dato label="Megafonía" valor={megTurno.length} nota={`${megTurno.filter(m => m.satisfactorio).length} satisfactorias en el turno`} tono="ambar" />
      </section>

      <section className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        {/* ── Últimas incidencias ── */}
        <div className="card min-w-0 p-0">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-700">Últimas incidencias</h2>
            <Link to="/bitacora" className="text-xs font-semibold text-primary hover:underline">Ver matriz</Link>
          </div>
          <table className="w-full table-fixed">
            <colgroup><col className="w-16" /><col /><col className="w-28" /><col className="w-48" /><col className="w-28" /></colgroup>
            <thead className="bg-slate-50"><tr><th className="th">Hora</th><th className="th">Clasificación</th><th className="th">Alerta</th><th className="th">Cámara · barrio</th><th className="th">Estado</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {incidencias.slice(0, 9).map(e => (
                <tr key={e.id} className="cursor-pointer hover:bg-primary-soft/50" onClick={() => setSel(e.id)}>
                  <td className="td whitespace-nowrap tabular-nums">{e.hora.slice(0, 5)}</td>
                  <td className="td"><span className="block truncate font-semibold" title={nombreClasif(e)}>{nombreClasif(e)}</span><span className="block truncate text-xs text-slate-500">{e.n2} · {e.idCatalogo}</span></td>
                  <td className="td"><AlertaTag a={e.alerta} corto /></td>
                  <td className="td"><span className="block truncate text-sm">{e.camara}</span><span className="block truncate text-xs text-slate-500">{e.barrio ? `${e.barrio} · ` : ''}{e.zona}</span></td>
                  <td className="td"><EstadoBadge e={e.estado} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* ── Pendientes de cierre ── */}
        <div className="card flex min-h-0 flex-col">
          <div className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-slate-700"><AlertTriangle className="h-4 w-4 text-primary" /> Pendientes de cierre ({pendientes.length})</div>
          <ul className="max-h-[520px] flex-1 space-y-2 overflow-y-auto pr-1">
            {pendientes.slice(0, 20).map(e => (
              <li key={e.id}>
                <button type="button" onClick={() => setSel(e.id)} className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:border-primary/40 hover:bg-primary-soft/40">
                  <span className="min-w-0"><b className="block truncate">{nombreClasif(e)}</b><span className="text-xs text-slate-500">{e.camara} · {e.hora.slice(0, 5)}</span></span>
                  <span className="flex shrink-0 flex-col items-end gap-1"><AlertaTag a={e.alerta} corto /><EstadoBadge e={e.estado} /></span>
                </button>
              </li>
            ))}
            {pendientes.length === 0 && <li className="text-sm text-slate-500">Sin pendientes.</li>}
          </ul>
          {pendientes.length > 20 && <Link to="/bitacora" className="mt-2 text-xs font-semibold text-primary hover:underline">Ver los {pendientes.length} en la matriz</Link>}
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-3">
        <div className="card">
          <div className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-700">Por alerta · turno</div>
          <div className="space-y-2.5">{alertas.map(([a, n]) => <Barra key={a} label={a} n={n} max={Math.max(...alertas.map(x => x[1]))} color={colorAlertaHex(a)} />)}</div>
          {alertas.length === 0 && <p className="text-sm text-slate-500">Sin incidencias en el turno.</p>}
        </div>
        <div className="card">
          <div className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-700">Por servicio · turno</div>
          <div className="space-y-2.5">{porServicio.map(([s, n]) => <Barra key={s} label={s} n={n} max={porServicio[0][1]} />)}</div>
          {porServicio.length === 0 && <p className="text-sm text-slate-500">Sin incidencias en el turno.</p>}
        </div>
        <div className="card">
          <div className="mb-3 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-slate-700"><Megaphone className="h-4 w-4 text-amber-600" /> Megafonía reciente</div>
            <Link to="/megafonia" className="text-xs font-semibold text-primary hover:underline">Ver registro</Link>
          </div>
          <ul className="space-y-2">
            {megafonia.slice(0, 5).map(m => (
              <li key={m.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm">
                <span className="min-w-0"><b className="block truncate">{m.barrio || m.zona || m.camara}</b><span className="text-xs text-slate-500">{m.hora.slice(0, 5)} · {m.camara} · {m.veces}×</span></span>
                {m.satisfactorio
                  ? <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-emerald-700"><CheckCircle2 className="h-4 w-4" />Satisfactorio</span>
                  : <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-amber-700"><XCircle className="h-4 w-4" />Seguimiento</span>}
              </li>
            ))}
            {megafonia.length === 0 && <li className="text-sm text-slate-500">Sin registros de megafonía.</li>}
          </ul>
        </div>
      </section>
      {inc && <IncidenciaDrawer inc={inc} onClose={() => setSel(null)} />}
    </div>
  )
}
