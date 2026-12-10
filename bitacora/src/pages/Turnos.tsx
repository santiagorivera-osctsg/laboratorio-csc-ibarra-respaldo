import { useState } from 'react'
import { Play, Printer } from 'lucide-react'
import { useStore } from '../lib/store'
import type { NombreTurno, Turno } from '../lib/types'
import { ahoraISO, fmtFechaHora, fmtMin, indicadores } from '../lib/utils'
import { PageHeader } from '../components/ui'
import { CeldasMatriz, EncabezadoMatriz } from '../components/FilaMatriz'

export default function Turnos() {
  const { turnos, turnoActivo, incidencias, catalogos, sesion, abrirTurno, cerrarTurno } = useStore()
  const evaluadoresCat = catalogos.usuarios.filter(u => u.rol === 'Evaluador de operaciones').map(u => u.nombre)
  const supervisores = catalogos.usuarios.filter(u => u.rol !== 'Evaluador de operaciones').map(u => u.nombre)
  const h = new Date().getHours()
  const [nombre, setNombre] = useState<NombreTurno>(h >= 6 && h < 14 ? 'Diurno' : h >= 14 && h < 22 ? 'Vespertino' : 'Nocturno')
  const [supervisor, setSupervisor] = useState(sesion?.rol !== 'Evaluador de operaciones' ? sesion?.usuario ?? '' : supervisores[0] ?? '')
  const [evals, setEvals] = useState<string[]>(evaluadoresCat.slice(0, 4))
  const [novedades, setNovedades] = useState('')
  const [recibe, setRecibe] = useState(supervisores[0] ?? '')
  const [acta, setActa] = useState<Turno | null>(null)
  const puede = sesion?.rol !== 'Evaluador de operaciones'
  const delTurno = turnoActivo ? incidencias.filter(e => e.turnoId === turnoActivo.id) : []
  const k = indicadores(delTurno)
  const pendientes = delTurno.filter(e => e.estado !== 'Cerrada')

  if (acta) return <ActaEntrega turno={acta} onVolver={() => setActa(null)} />

  return (
    <div>
      <PageHeader kicker="Entrega de sala" titulo="Turnos y entrega" />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_440px]">
        <section className="card">
          {turnoActivo ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="section-title">Turno en curso</div>
                  <h2 className="mt-1 text-xl font-bold">{turnoActivo.nombre} · desde {fmtFechaHora(turnoActivo.inicio)}</h2>
                  <p className="text-sm text-slate-600">{turnoActivo.supervisor} · Evaluadores: {turnoActivo.evaluadores.join(', ')}</p>
                </div>
                <span className="badge bg-emerald-100 text-emerald-800">Abierto</span>
              </div>
              <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
                {([['Incidencias', k.total], ['Abiertas', k.abiertas], ['En gestión', k.enGestion], ['Cerradas', k.cerradas], ['Alerta roja', k.rojas]] as const).map(([l, v]) => (
                  <div key={l} className="rounded-lg bg-slate-50 p-3"><div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{l}</div><div className="text-2xl font-bold">{v}</div></div>
                ))}
              </div>
              <div className="mt-6 border-t border-slate-100 pt-5">
                <div className="section-title mb-3">Cierre y entrega del turno</div>
                {pendientes.length > 0 && <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">{pendientes.length} incidencias siguen abiertas o en gestión y pasarán al turno entrante. Consígnelas en las novedades.</div>}
                <label className="block"><span className="label">Novedades para la entrega</span>
                  <textarea className="input min-h-[110px]" value={novedades} onChange={e => setNovedades(e.target.value)} placeholder="Incidencias en gestión, cámaras fuera de servicio, coordinaciones pendientes, consignas…" />
                </label>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <label className="block"><span className="label">Recibe el turno</span>
                    <select className="input" value={recibe} onChange={e => setRecibe(e.target.value)}>{catalogos.usuarios.map(u => <option key={u.nombre}>{u.nombre}</option>)}</select>
                  </label>
                  <div className="flex items-end">
                    <button type="button" className="btn-primary w-full" disabled={!puede || !novedades.trim()}
                      onClick={() => { cerrarTurno(turnoActivo.id, novedades.trim(), recibe); setActa({ ...turnoActivo, estado: 'Cerrado', novedades: novedades.trim(), recibe, fin: ahoraISO() }); setNovedades('') }}>
                      Cerrar turno y generar acta
                    </button>
                  </div>
                </div>
                {!puede && <p className="mt-2 text-xs text-slate-500">Solo un supervisor puede cerrar el turno.</p>}
              </div>
            </>
          ) : (
            <>
              <div className="section-title">Apertura de turno</div>
              <h2 className="mt-1 text-xl font-bold">No hay turno abierto</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <label className="block"><span className="label">Turno</span>
                  <select className="input" value={nombre} onChange={e => setNombre(e.target.value as NombreTurno)}><option>Diurno</option><option>Vespertino</option><option>Nocturno</option></select>
                </label>
                <label className="block"><span className="label">Supervisor</span>
                  <select className="input" value={supervisor} onChange={e => setSupervisor(e.target.value)}>{supervisores.map(u => <option key={u}>{u}</option>)}</select>
                </label>
              </div>
              <div className="mt-4">
                <span className="label">Evaluadores de operaciones en sala</span>
                <div className="flex flex-wrap gap-2">
                  {evaluadoresCat.map(o => {
                    const on = evals.includes(o)
                    return <button key={o} type="button" aria-pressed={on} onClick={() => setEvals(on ? evals.filter(x => x !== o) : [...evals, o])}
                      className={`rounded-full border px-3 py-1.5 text-xs font-semibold ${on ? 'border-primary bg-primary text-white' : 'border-slate-300 text-slate-600'}`}>{o}</button>
                  })}
                </div>
              </div>
              <button type="button" className="btn-primary mt-5" disabled={!puede || evals.length === 0} onClick={() => abrirTurno({ nombre, supervisor, evaluadores: evals })}><Play className="h-4 w-4" /> Abrir turno</button>
              {!puede && <p className="mt-2 text-xs text-slate-500">Solo un supervisor puede abrir el turno.</p>}
            </>
          )}
        </section>

        <section className="card p-0">
          <div className="border-b border-slate-100 px-5 py-3 text-sm font-bold uppercase tracking-wider text-slate-700">Historial de turnos</div>
          <ul className="max-h-[70vh] divide-y divide-slate-100 overflow-y-auto">
            {turnos.map(t => {
              const kt = indicadores(incidencias.filter(e => e.turnoId === t.id))
              return (
                <li key={t.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                  <div>
                    <div className="font-semibold">{t.nombre} · {fmtFechaHora(t.inicio).slice(0, 16)}</div>
                    <div className="text-xs text-slate-500">{kt.total} incidencias · {kt.rojas} rojas · {kt.cerradas} cerradas · {t.supervisor}</div>
                  </div>
                  {t.estado === 'Cerrado' ? <button type="button" className="btn-ghost" onClick={() => setActa(t)}><Printer className="h-4 w-4" /> Acta</button> : <span className="badge bg-emerald-100 text-emerald-800">Abierto</span>}
                </li>
              )
            })}
          </ul>
        </section>
      </div>
    </div>
  )
}

function ActaEntrega({ turno, onVolver }: { turno: Turno; onVolver: () => void }) {
  const { incidencias } = useStore()
  const ev = incidencias.filter(e => e.turnoId === turno.id)
  const k = indicadores(ev)
  return (
    <div className="acta-hoja mx-auto max-w-7xl">
      <div className="no-print mb-4 flex gap-2">
        <button type="button" className="btn-secondary" onClick={onVolver}>Volver</button>
        <button type="button" className="btn-primary" onClick={() => window.print()}><Printer className="h-4 w-4" /> Imprimir acta</button>
      </div>
      {/* el acta se imprime en horizontal para que quepan las columnas de la Matriz */}
      <style>{`
        @page { size: A4 landscape; margin: 8mm }
        .acta-matriz { table-layout: fixed; width: 100% }
        .acta-matriz th, .acta-matriz td { white-space: normal !important; overflow-wrap: anywhere; vertical-align: top }
        .acta-matriz td.whitespace-nowrap, .acta-matriz .truncate { white-space: normal !important; overflow: visible; text-overflow: clip }
        .acta-matriz .badge, .acta-matriz td > span.rounded-md { white-space: nowrap !important }
        .acta-matriz td:first-child .font-mono { overflow-wrap: normal; word-break: keep-all; letter-spacing: -0.02em }
        @media print {
          main { padding: 0 !important }
          .acta-hoja { max-width: none !important; margin: 0 !important }
          .acta-hoja .card { border: 0; padding: 0 !important }
          .acta-matriz { font-size: 8px; line-height: 1.25 }
          .acta-matriz .th, .acta-matriz .td { padding: 3px 4px }
          .acta-matriz .text-xs, .acta-matriz .text-\[11px\] { font-size: 7.5px }
          .acta-matriz tr { break-inside: avoid }
          .acta-matriz thead { display: table-header-group }
        }
      `}</style>
      <article className="card space-y-5 p-8">
        <div className="flex items-center justify-between gap-4 border-b-4 border-primary pb-4">
          <img src="/logo-gad-ibarra.png" alt="GAD Municipal San Miguel de Ibarra" className="h-14 w-auto" />
          <div className="text-right">
            <div className="text-xs font-bold uppercase tracking-wider text-primary">Centro de Seguridad Ciudadana · Videoevaluación</div>
            <h1 className="text-xl font-bold">Acta de entrega de turno</h1>
            <div className="text-xs text-slate-500">{turno.id}</div>
          </div>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
          <div><dt className="label">Turno</dt><dd>{turno.nombre}</dd></div>
          <div><dt className="label">Inicio</dt><dd>{fmtFechaHora(turno.inicio)}</dd></div>
          <div><dt className="label">Cierre</dt><dd>{fmtFechaHora(turno.fin)}</dd></div>
          <div><dt className="label">Supervisor</dt><dd>{turno.supervisor}</dd></div>
          <div className="col-span-2 sm:col-span-4"><dt className="label">Evaluadores de operaciones</dt><dd>{turno.evaluadores.join(', ')}</dd></div>
        </dl>
        <div className="grid grid-cols-3 gap-3 text-center sm:grid-cols-6">
          {([['Incidencias', k.total], ['Abiertas', k.abiertas], ['En gestión', k.enGestion], ['Cerradas', k.cerradas], ['Alerta roja', k.rojas], ['Prom. cierre', fmtMin(k.promCierre)]] as const).map(([l, v]) => (
            <div key={l} className="rounded-lg bg-slate-50 p-2"><div className="text-[10px] font-bold uppercase text-slate-500">{l}</div><div className="text-lg font-bold">{v}</div></div>
          ))}
        </div>
        <section><div className="label">Novedades</div><p className="whitespace-pre-wrap rounded-lg border border-slate-200 p-3 text-sm">{turno.novedades || '—'}</p></section>
        <div className="section-title">Incidencias registradas en el turno ({ev.length})</div>
        <div className="overflow-x-auto print:overflow-visible">
        <table className="acta-matriz w-full min-w-[980px] text-sm print:min-w-0">
          <colgroup>
            <col style={{ width: '14%' }} /><col style={{ width: '19%' }} /><col style={{ width: '6%' }} /><col style={{ width: '4%' }} /><col style={{ width: '8%' }} />
            <col style={{ width: '16%' }} /><col style={{ width: '13%' }} /><col style={{ width: '9%' }} /><col style={{ width: '7%' }} /><col style={{ width: '4%' }} />
          </colgroup>
          <thead className="bg-slate-50"><EncabezadoMatriz impresion /></thead>
          <tbody className="divide-y divide-slate-100">
            {ev.map(e => <tr key={e.id} className="break-inside-avoid"><CeldasMatriz e={e} impresion /></tr>)}
          </tbody>
        </table>
        </div>
        <div className="grid grid-cols-2 gap-10 pt-12 text-center text-sm">
          <div className="border-t border-slate-400 pt-2">Entrega: {turno.supervisor}</div>
          <div className="border-t border-slate-400 pt-2">Recibe: {turno.recibe || '—'}</div>
        </div>
      </article>
    </div>
  )
}
