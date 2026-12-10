import type { Incidencia } from '../lib/types'
import { CATALOGO, SERVICIOS, tiposPermitidos, tipoDetalle } from '../lib/matriz'
import { fmtMin, mediana } from '../lib/utils'

const pct = (a: number, b: number) => (b ? Math.round((a / b) * 1000) / 10 : 0)
const minutos = (desde: string, hasta: string) => (new Date(hasta).getTime() - new Date(desde).getTime()) / 60000

function Medidor({ label, valor, meta, nota }: { label: string; valor: number; meta: number; nota: string }) {
  const ok = valor >= meta
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{label}</span>
        <span className={`text-lg font-bold tabular-nums ${ok ? 'text-emerald-700' : 'text-amber-700'}`}>{valor}%</span>
      </div>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${ok ? 'bg-emerald-500' : 'bg-amber-500'}`} style={{ width: `${Math.min(100, valor)}%` }} /></div>
      <div className="mt-1 text-[11px] text-slate-500">{nota} · meta {meta}%</div>
    </div>
  )
}

/** Indicadores de calidad de la información registrada (completitud, oportunidad, consistencia, cobertura) */
export default function CalidadDatos({ rows }: { rows: Incidencia[] }) {
  const n = rows.length
  const cats = new Set(rows.map(r => r.idCatalogo))
  const conEvid = rows.filter(r => r.evidenciaArchivo && r.evidenciaUbicacion).length
  const conImg = rows.filter(r => r.evidenciaImg).length
  const conObs = rows.filter(r => r.observaciones.trim().length >= 40).length
  const conDet = rows.filter(r => tipoDetalle(r.n1, r.n2))
  const detOk = conDet.filter(r => r.detalle.total != null && (tipoDetalle(r.n1, r.n2) === 'plata' ? !!r.detalle.actitud : !!r.detalle.vulnerabilidad)).length
  const demoras = rows.map(r => minutos(`${r.fecha}T${r.hora}`, r.registro)).filter(x => x >= 0)
  const oportunas = demoras.filter(x => x <= 10).length
  const ahora = Date.now()
  const pendientesViejos = rows.filter(r => r.estado !== 'Cerrada' && (ahora - new Date(`${r.fecha}T${r.hora}`).getTime()) / 3600000 > 24).length
  const coordOk = rows.filter(r => r.lat > 0 && r.lat < 1 && r.lon > -78.7 && r.lon < -77.7).length
  const tipoOk = rows.filter(r => tiposPermitidos(r.captura).includes(r.tipoAplicado)).length
  const sinAlerta = rows.filter(r => r.alerta === 'Sin alerta en catálogo').length
  const sinRegistro = CATALOGO.filter(c => !cats.has(c.id))

  return (
    <section className="card space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div><div className="section-title">Calidad de la información</div><h2 className="text-lg font-bold">Completitud, oportunidad, consistencia y cobertura</h2></div>
        <span className="text-xs text-slate-500">{n} registros evaluados · {rows.filter(r => r.sintetico).length} sintéticos</span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Medidor label="Cobertura del catálogo" valor={pct(cats.size, CATALOGO.length)} meta={100} nota={`${cats.size} de ${CATALOGO.length} categorías con registros`} />
        <Medidor label="Con evidencia registrada" valor={pct(conEvid, n)} meta={90} nota={`${conEvid} con archivo y ubicación · ${conImg} con fotograma`} />
        <Medidor label="Hechos observados completos" valor={pct(conObs, n)} meta={95} nota="Observación de 40 caracteres o más" />
        <Medidor label="Detalle Plata / Azul completo" valor={pct(detOk, conDet.length)} meta={100} nota={`${detOk} de ${conDet.length} registros que lo exigen`} />
        <Medidor label="Registro oportuno" valor={pct(oportunas, demoras.length)} meta={90} nota={`≤10 min desde el incidente · mediana ${fmtMin(mediana(demoras))}`} />
        <Medidor label="Sin pendientes > 24 h" valor={pct(n - pendientesViejos, n)} meta={98} nota={`${pendientesViejos} abiertas o en gestión hace más de 24 h`} />
        <Medidor label="Coordenadas válidas" valor={pct(coordOk, n)} meta={100} nota="Dentro del área del cantón" />
        <Medidor label="Tipo aplicado permitido" valor={pct(tipoOk, n)} meta={100} nota={`${sinAlerta} con «Sin alerta en catálogo»`} />
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <div className="label">Cobertura por servicio</div>
          <div className="space-y-2">
            {SERVICIOS.map(s => {
              const tot = CATALOGO.filter(c => c.n1 === s).length
              const con = CATALOGO.filter(c => c.n1 === s && cats.has(c.id)).length
              return (
                <div key={s} className="grid grid-cols-[minmax(0,14rem)_1fr_4.5rem] items-center gap-3 text-sm">
                  <span className="truncate text-slate-600" title={s}>{s}</span>
                  <div className="h-2.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-primary" style={{ width: `${pct(con, tot)}%` }} /></div>
                  <span className="text-right text-xs font-semibold tabular-nums">{con}/{tot}</span>
                </div>
              )
            })}
          </div>
        </div>
        <div>
          <div className="label">Categorías sin registros en el período ({sinRegistro.length})</div>
          {sinRegistro.length === 0 ? <p className="text-sm text-emerald-700">Todas las categorías del catálogo tienen al menos un registro.</p> : (
            <ul className="max-h-48 space-y-1 overflow-y-auto text-xs text-slate-600">
              {sinRegistro.slice(0, 60).map(c => <li key={c.id}><span className="font-mono">{c.id}</span> · {c.n2} › {c.n3}</li>)}
            </ul>
          )}
        </div>
      </div>
    </section>
  )
}
