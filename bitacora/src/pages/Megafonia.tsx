import { useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, Download, Megaphone, RotateCcw, Trash2, XCircle } from 'lucide-react'
import { useStore } from '../lib/store'
import type { RegistroMegafonia } from '../lib/types'
import { textoScript } from '../lib/seed'
import { fmtCoord, fmtFecha, fmtFechaHora, horaActual, hoyISO } from '../lib/utils'
import { Campo, Kpi, PageHeader } from '../components/ui'
import PestanasRegistro from '../components/PestanasRegistro'
import UbicacionCamara, { useBarrioZona, type PuntoCamara } from '../components/UbicacionCamara'

type SiNo = boolean | null

function PreguntaSiNo({ label, valor, onChange, n }: { label: string; valor: SiNo; onChange: (v: boolean) => void; n: number }) {
  return (
    <fieldset className={`flex items-center justify-between gap-3 rounded-lg border px-3 py-2 text-sm font-semibold ${valor === null ? 'border-slate-300' : valor ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : 'border-amber-300 bg-amber-50 text-amber-900'}`}>
      <legend className="sr-only">{label}</legend>
      <span><span className="mr-1.5 text-slate-400">{n}.</span>{label}</span>
      <span className="flex shrink-0 gap-1">
        {(['Sí', 'No'] as const).map(v => {
          const on = valor !== null && (v === 'Sí') === valor
          return <button key={v} type="button" role="radio" aria-checked={on} onClick={() => onChange(v === 'Sí')}
            className={`rounded-md px-3 py-1 text-xs ${on ? 'bg-surface-dark text-white' : 'bg-white text-slate-600 ring-1 ring-slate-300'}`}>{v}</button>
        })}
      </span>
    </fieldset>
  )
}

const siNo = (b: boolean) => (b ? 'Sí' : 'No')

function exportarMegafonia(rows: RegistroMegafonia[]) {
  const cols: [string, (m: RegistroMegafonia) => string | number][] = [
    ['ID', m => m.id], ['Tipo de evento', m => m.tipoEvento], ['Fecha', m => fmtFecha(m.fecha)], ['Hora', m => m.hora], ['Estación', m => m.estacion],
    ['Evaluador', m => m.evaluador], ['Cámara', m => m.camara], ['Latitud', m => fmtCoord(m.lat)], ['Longitud', m => fmtCoord(m.lon)],
    ['Barrio', m => m.barrio], ['Zona', m => m.zona], ['Script', m => m.script], ['Número de veces', m => m.veces],
    ['Resultado satisfactorio', m => siNo(m.satisfactorio)], ['Llegó la unidad', m => siNo(m.llegoUnidad)], ['Se resolvió con la unidad', m => siNo(m.resueltoUnidad)],
    ['Observaciones / pasos siguientes', m => m.observaciones], ['Fecha hora registro', m => fmtFechaHora(m.registro)], ['Origen', m => (m.sintetico ? 'Sintético' : 'Real')],
  ]
  const esc = (v: string | number) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = '﻿' + [cols.map(c => esc(c[0])).join(';'), ...rows.map(r => cols.map(c => esc(c[1](r))).join(';'))].join('\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a'); a.href = url; a.download = 'registro-megafonia-csc-ibarra.csv'; a.click(); URL.revokeObjectURL(url)
}

export default function Megafonia() {
  const { catalogos, megafonia, guardarMegafonia, borrarMegafonia, sesion, turnoActivo } = useStore()
  const evaluadores = catalogos.usuarios.filter(u => u.rol === 'Evaluador de operaciones').map(u => u.nombre)
  const supervisor = sesion?.rol !== 'Evaluador de operaciones'

  const [fecha, setFecha] = useState(hoyISO())
  const [hora, setHora] = useState(horaActual())
  const [estacion, setEstacion] = useState(catalogos.estaciones[0] ?? '')
  const [evaluador, setEvaluador] = useState(evaluadores.includes(sesion?.usuario ?? '') ? sesion!.usuario : '')
  const [punto, setPunto] = useState<PuntoCamara>({ camara: '', lat: '', lon: '', azimut: '' })
  const [plantilla, setPlantilla] = useState(0)
  const [scriptManual, setScriptManual] = useState<string | null>(null)
  const [veces, setVeces] = useState('1')
  const [satisfactorio, setSatisfactorio] = useState<SiNo>(null)
  const [llegoUnidad, setLlegoUnidad] = useState<SiNo>(null)
  const [resueltoUnidad, setResueltoUnidad] = useState<SiNo>(null)
  const [observaciones, setObs] = useState('')
  const [guardado, setGuardado] = useState('')
  const [filtro, setFiltro] = useState<'todos' | 'pendientes' | 'reales'>('todos')

  const geo = useBarrioZona(punto, catalogos.camaras)
  const plantillas = catalogos.scriptsMegafonia
  const script = scriptManual ?? (plantillas[plantilla] ? textoScript(plantillas[plantilla], { barrio: geo.barrio, zona: geo.zona, hora }) : '')
  const nVeces = Number(veces)
  // Observaciones obligatorias si cualquiera de las preguntas 3, 4 o 5 es «No»
  const pideObs = satisfactorio === false || llegoUnidad === false || resueltoUnidad === false
  const motivoObs = [satisfactorio === false && 'resultado no satisfactorio', llegoUnidad === false && 'no llegó la unidad', resueltoUnidad === false && 'no se resolvió con la unidad'].filter(Boolean).join(' · ')

  // Validación (RF-05 y reglas de lógica condicional)
  const faltan = [
    !fecha && 'fecha', !hora && 'hora', !estacion && 'estación', !evaluador && 'evaluador', !punto.camara && 'cámara',
    (punto.lat === '' || punto.lon === '' || Math.abs(Number(punto.lat)) > 90 || Math.abs(Number(punto.lon)) > 180) && 'latitud/longitud',
    !script.trim() && 'script', !(Number.isInteger(nVeces) && nVeces >= 1) && 'número de veces (entero ≥ 1)',
    satisfactorio === null && '¿resultado satisfactorio?', llegoUnidad === null && '¿llegó la unidad?', resueltoUnidad === null && '¿se resolvió con la unidad?',
    pideObs && !observaciones.trim() && 'observaciones / pasos siguientes',
  ].filter(Boolean) as string[]
  const listo = faltan.length === 0

  const limpiar = () => {
    setHora(horaActual()); setScriptManual(null); setVeces('1'); setSatisfactorio(null); setLlegoUnidad(null); setResueltoUnidad(null); setObs('')
  }
  const guardar = () => {
    if (!listo) return
    const nuevo = guardarMegafonia({
      fecha, hora, estacion, evaluador, camara: punto.camara, lat: Number(punto.lat), lon: Number(punto.lon), barrio: geo.barrio, zona: geo.zona,
      script: script.trim(), veces: nVeces, satisfactorio: !!satisfactorio, llegoUnidad: !!llegoUnidad, resueltoUnidad: !!resueltoUnidad,
      observaciones: pideObs ? observaciones.trim() : '',
    })
    setGuardado(`Guardado: ${nuevo.id} · ${nuevo.barrio || nuevo.zona}`)
    limpiar()
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const lista = useMemo(() => megafonia.filter(m => filtro === 'todos' || (filtro === 'pendientes' ? !!m.observaciones : !m.sintetico)), [megafonia, filtro])
  const pct = (n: number) => (megafonia.length ? `${Math.round((100 * n) / megafonia.length)} %` : '—')

  return (
    <div className="mx-auto max-w-[1500px]">
      <PestanasRegistro />
      <PageHeader kicker="Alerta de prevención · Megafonía" titulo="Registro de Megafonía">
        <button type="button" className="btn-secondary" onClick={() => { if (confirm('Se vaciarán los campos del formulario. ¿Continuar?')) limpiar() }}><RotateCcw className="h-4 w-4" /> Nuevo registro</button>
      </PageHeader>
      {!turnoActivo && <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">No hay turno abierto: el registro se guardará sin asociarse a una entrega de turno.</div>}
      {guardado && <div className="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-800" role="status">{guardado}</div>}

      <div className={`sticky top-[57px] z-[500] mb-5 flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3 text-sm shadow-sm ${listo ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : 'border-slate-300 bg-slate-50 text-slate-700'}`} role="status">
        {listo ? <CheckCircle2 className="h-5 w-5 shrink-0" /> : <AlertTriangle className="h-5 w-5 shrink-0" />}
        <b>{listo ? 'Listo para guardar' : 'Complete el registro'}</b>
        {!listo && <span className="text-xs">· Falta: {faltan.join(' · ')}</span>}
        <button type="button" className="btn-primary ml-auto" disabled={!listo} onClick={guardar}><Megaphone className="h-4 w-4" /> Guardar registro</button>
      </div>

      {/* ── Datos de la alerta: franja superior ── */}
      <section className="card mb-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="section-title">Datos de la alerta</div>
          <span className="inline-flex items-center gap-1.5 rounded-md bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-900"><Megaphone className="h-3.5 w-3.5" />Tipo de evento: Alerta de Prevención</span>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Campo label="Fecha"><input type="date" className="input" value={fecha} onChange={e => setFecha(e.target.value)} /></Campo>
          <Campo label="Hora"><input type="time" step={1} className="input" value={hora} onChange={e => setHora(e.target.value.length === 5 ? e.target.value + ':00' : e.target.value)} /></Campo>
          <Campo label="Estación"><select className="input" value={estacion} onChange={e => setEstacion(e.target.value)}><option value="">Seleccione…</option>{catalogos.estaciones.map(o => <option key={o}>{o}</option>)}</select></Campo>
          <Campo label="Evaluador de operaciones"><select className="input" value={evaluador} onChange={e => setEvaluador(e.target.value)}><option value="">Seleccione…</option>{evaluadores.map(o => <option key={o}>{o}</option>)}</select></Campo>
        </div>
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        {/* ── Ubicación ── */}
        <section className="card space-y-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div className="section-title">Ubicación de la cámara con megáfono</div>
            <span className="text-[11px] text-slate-500">Solo postes con megáfono · guarda lat/lon, barrio y zona</span>
          </div>
          <UbicacionCamara camaras={catalogos.camaras} valor={punto} onChange={setPunto} soloMegafono alto={360} />
        </section>

        {/* ── Panel derecho: formulario de megafonía (RF-05); queda a la vista al desplazarse por el mapa ── */}
        <section className="card space-y-4 self-start xl:sticky xl:top-36">
          <div className="section-title">Formulario de megafonía</div>
          <div>
            <span className="label"><span className="mr-1 text-slate-400">1.</span>Script automático</span>
            <select className="input mb-2" value={plantilla} onChange={e => { setPlantilla(Number(e.target.value)); setScriptManual(null) }}>
              {plantillas.map((p, k) => <option key={k} value={k}>{`Plantilla ${k + 1} · ${p.slice(0, 60)}…`}</option>)}
            </select>
            <textarea className="input min-h-[96px] resize-y text-sm" value={script} onChange={e => setScriptManual(e.target.value)} aria-label="Texto del script" />
            <p className="mt-1 text-[11px] text-slate-500">{scriptManual === null ? 'Se completa con el barrio y la zona de la cámara.' : <>Editado a mano · <button type="button" className="underline" onClick={() => setScriptManual(null)}>volver a la plantilla</button></>}</p>
          </div>
          <Campo label="2. Número de veces">
            <input type="number" min={1} step={1} className="input w-32" value={veces} onChange={e => setVeces(e.target.value)} />
          </Campo>
          <PreguntaSiNo n={3} label="¿Resultado satisfactorio de la megafonía?" valor={satisfactorio} onChange={setSatisfactorio} />
          <PreguntaSiNo n={4} label="¿Llegó la unidad de gestión al sitio?" valor={llegoUnidad} onChange={setLlegoUnidad} />
          <PreguntaSiNo n={5} label="¿Se resolvió con la unidad?" valor={resueltoUnidad} onChange={setResueltoUnidad} />
          {pideObs && (
            <Campo label={`6. Observaciones / Pasos siguientes a tomar (obligatorio · ${motivoObs})`}>
              <textarea className="input min-h-[96px] resize-y" autoFocus value={observaciones} onChange={e => setObs(e.target.value)} placeholder="Documente el escalamiento o seguimiento." />
            </Campo>
          )}
        </section>
      </div>

      {/* ── Registros ── */}
      <div className="mt-6 grid gap-4 sm:grid-cols-4">
        <Kpi label="Alertas de prevención" valor={megafonia.length} />
        <Kpi label="Resultado satisfactorio" valor={pct(megafonia.filter(m => m.satisfactorio).length)} />
        <Kpi label="Llegó la unidad" valor={pct(megafonia.filter(m => m.llegoUnidad).length)} />
        <Kpi label="Con pasos siguientes" valor={megafonia.filter(m => !!m.observaciones).length} nota="Alguna respuesta «No» en 3, 4 o 5" destacado />
      </div>
      <section className="card mt-5 overflow-hidden p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-4 py-3">
          <div className="section-title">Registros de megafonía</div>
          <select className="input ml-auto w-auto py-1 text-xs" value={filtro} onChange={e => setFiltro(e.target.value as typeof filtro)} aria-label="Filtro">
            <option value="todos">Todos</option><option value="pendientes">Con pasos siguientes</option><option value="reales">Solo reales (sin sintéticos)</option>
          </select>
          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => exportarMegafonia(lista)}><Download className="h-3.5 w-3.5" /> CSV</button>
        </div>
        <div className="max-h-[520px] overflow-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-white"><tr>
              <th className="th">Fecha</th><th className="th">Cámara · barrio / zona</th><th className="th">Estación / evaluador</th><th className="th">Script</th>
              <th className="th">Veces</th><th className="th">Satisf.</th><th className="th">Unidad</th><th className="th">Resuelto</th><th className="th">Observaciones / pasos siguientes</th>
              {supervisor && <th className="th"><span className="sr-only">Borrar</span></th>}
            </tr></thead>
            <tbody>
              {lista.slice(0, 300).map(m => (
                <tr key={m.id} className="border-t border-slate-100 align-top">
                  <td className="td whitespace-nowrap"><b className="tabular-nums">{fmtFecha(m.fecha)} {m.hora.slice(0, 5)}</b>{m.sintetico && <span className="block text-[10px] text-slate-400">sintético</span>}</td>
                  <td className="td whitespace-nowrap"><b>{m.camara}</b><span className="block text-xs text-slate-500">{m.barrio}{m.barrio && m.zona ? ' · ' : ''}{m.zona}</span></td>
                  <td className="td whitespace-nowrap">{m.estacion}<span className="block max-w-[160px] truncate text-xs text-slate-500">{m.evaluador}</span></td>
                  <td className="td max-w-[280px]"><span className="line-clamp-2 text-xs text-slate-600" title={m.script}>{m.script}</span></td>
                  <td className="td text-center tabular-nums">{m.veces}</td>
                  {[m.satisfactorio, m.llegoUnidad, m.resueltoUnidad].map((b, k) => (
                    <td key={k} className="td">{b ? <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-label="Sí" /> : <XCircle className="h-4 w-4 text-amber-600" aria-label="No" />}</td>
                  ))}
                  <td className="td max-w-[260px] text-xs text-slate-600">{m.observaciones || '—'}</td>
                  {supervisor && <td className="td"><button type="button" className="btn-ghost p-1" aria-label={`Borrar ${m.id}`} onClick={() => { if (prompt(`Para borrar escriba el ID: ${m.id}`) === m.id) borrarMegafonia(m.id) }}><Trash2 className="h-4 w-4" /></button></td>}
                </tr>
              ))}
              {!lista.length && <tr><td className="td py-8 text-center text-slate-500" colSpan={10}>Sin registros.</td></tr>}
            </tbody>
          </table>
        </div>
        {lista.length > 300 && <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500">Se muestran los 300 más recientes de {lista.length}. Exporte a CSV para ver todos.</p>}
      </section>
    </div>
  )
}
