import { useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { EstadoBadge, Kpi, PageHeader } from '../components/ui'
import { duracionMin, type Conexion, type EstadoFallas, type Falla } from '../lib/fallas'
import { useStore } from '../lib/store'
import { fmtFechaHora, fmtMin } from '../lib/utils'

const FILTROS = ['Activas', 'Cerradas', 'Todas'] as const
const AVISO: Partial<Record<Conexion, string>> = {
  'sin-zabbix': 'Sin conexión con Zabbix. Se muestran los últimos datos; puede haber fallas nuevas sin registrar.',
  error: 'El registro de fallas no responde. Se reintenta cada 5 segundos.',
}

function Severidad({ n }: { n: number }) {
  return <span className={`inline-flex rounded-md px-2 py-0.5 text-xs font-bold ${n >= 5 ? 'bg-primary text-white' : 'bg-orange-100 text-orange-900'}`}>{n >= 5 ? 'Crítica' : 'Alta'}</span>
}

export default function Fallas() {
  const ctx = useOutletContext<EstadoFallas>()
  const { fallas, conexion } = ctx
  const [filtro, setFiltro] = useState<(typeof FILTROS)[number]>('Activas')
  const [elegida, setElegida] = useState<string | null>(null)
  const activas = fallas.filter(f => f.estado !== 'Cerrada')
  const cerradas = fallas.filter(f => f.estado === 'Cerrada')
  const filas = filtro === 'Activas' ? activas : filtro === 'Cerradas' ? cerradas : fallas
  const falla = fallas.find(f => f.id === elegida)

  return (
    <div>
      <PageHeader kicker="Alarmas de Zabbix · laboratorio" titulo="Fallas técnicas">
        <div className="flex gap-2" role="group" aria-label="Filtrar fallas">
          {FILTROS.map(x => <button key={x} type="button" aria-pressed={filtro === x} onClick={() => setFiltro(x)} className={`${filtro === x ? 'btn-primary' : 'btn-secondary'} min-h-[44px]`}>{x}</button>)}
        </div>
      </PageHeader>
      {AVISO[conexion] && <div role="alert" className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">{AVISO[conexion]}</div>}
      <p role="status" aria-atomic="true" className="sr-only">{conexion === 'cargando' ? 'Cargando fallas' : `${activas.length} fallas técnicas activas`}</p>
      <Indicadores activas={activas} cerradas={cerradas} />
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <section className="card overflow-x-auto p-0">
          <table className="w-full min-w-[720px]">
            <thead className="bg-slate-50"><tr>{['Falla', 'Severidad', 'Inicio', 'Duración', 'Estado'].map(h => <th key={h} scope="col" className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">
              {filas.map(f => (
                <tr key={f.id} className={f.id === elegida ? 'bg-primary-soft' : 'hover:bg-slate-50'}>
                  <td className="td">
                    <button type="button" onClick={() => setElegida(f.id)} aria-pressed={f.id === elegida} className="min-h-[44px] text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
                      <span className="block font-semibold text-slate-900 hover:underline">{f.titulo}</span>
                      <span className="text-xs text-slate-600">{f.id} · {f.nombre}{f.zona && ` · ${f.zona}`}</span>
                    </button>
                  </td>
                  <td className="td"><Severidad n={f.severidad} /></td>
                  <td className="td whitespace-nowrap tabular-nums">{fmtFechaHora(f.inicio)}</td>
                  <td className="td whitespace-nowrap tabular-nums">{fmtMin(duracionMin(f))}</td>
                  <td className="td"><EstadoBadge e={f.estado} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!filas.length && <p className="px-5 py-10 text-center text-sm text-slate-600">{conexion === 'cargando' ? 'Cargando fallas…' : filtro === 'Activas' ? 'No hay fallas activas.' : 'No hay fallas en esta lista.'}</p>}
        </section>
        {falla ? <Detalle key={falla.id} f={falla} {...ctx} /> : <section className="card text-sm text-slate-600">Seleccione una falla para ver su seguimiento, tomarla en gestión o agregar una nota.</section>}
      </div>
    </div>
  )
}

function Indicadores({ activas, cerradas }: { activas: Falla[]; cerradas: Falla[] }) {
  const promedio = cerradas.length ? cerradas.reduce((s, f) => s + duracionMin(f), 0) / cerradas.length : null
  return (
    <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Kpi label="Sin atender" valor={activas.filter(f => f.estado === 'Abierta').length} destacado />
      <Kpi label="En gestión" valor={activas.filter(f => f.estado === 'En gestión').length} />
      <Kpi label="Cerradas" valor={cerradas.length} />
      <Kpi label="Duración promedio" valor={fmtMin(promedio)} nota="Fallas cerradas" />
    </div>
  )
}

function Detalle({ f, gestionar, anotar }: { f: Falla } & EstadoFallas) {
  const { sesion } = useStore()
  const por = sesion?.usuario ?? ''
  const [nota, setNota] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const ejecutar = async (accion: Promise<string | null>) => {
    setEnviando(true)
    const e = await accion
    setError(e)
    setEnviando(false)
    return !e
  }
  return (
    <section className="card" aria-labelledby="falla-titulo">
      <div className="flex items-center justify-between gap-3"><span className="section-title">{f.id}</span><EstadoBadge e={f.estado} /></div>
      <h2 id="falla-titulo" className="mt-1 text-lg font-bold">{f.titulo}</h2>
      <p className="text-sm text-slate-600">{f.nombre}{f.zona && ` · ${f.zona}`}</p>
      {f.estado === 'Abierta' && <button type="button" className="btn-primary mt-4 min-h-[44px] w-full" disabled={enviando} onClick={() => ejecutar(gestionar(f.id, por))}>Tomar en gestión</button>}
      {f.estado !== 'Cerrada' && <p className="mt-2 text-xs text-slate-600">Se cierra sola cuando Zabbix confirma que el equipo se recuperó.</p>}
      <h3 className="label mt-5">Seguimiento</h3>
      <ol className="space-y-3 border-l-2 border-slate-200 pl-4">
        {f.traza.map((t, i) => <li key={i} className="text-sm"><div>{t.e}</div><div className="text-xs tabular-nums text-slate-600">{fmtFechaHora(t.t)} · {t.por}</div></li>)}
      </ol>
      <form className="mt-5" onSubmit={async e => { e.preventDefault(); if (await ejecutar(anotar(f.id, por, nota.trim()))) setNota('') }}>
        <label className="block"><span className="label">Agregar nota</span><textarea className="input min-h-[80px]" maxLength={900} value={nota} onChange={e => setNota(e.target.value)} /></label>
        {error && <p role="alert" className="mt-1 text-sm font-semibold text-primary">{error}</p>}
        <button type="submit" className="btn-secondary mt-2 min-h-[44px]" disabled={enviando || !nota.trim()}>Guardar nota</button>
      </form>
    </section>
  )
}
