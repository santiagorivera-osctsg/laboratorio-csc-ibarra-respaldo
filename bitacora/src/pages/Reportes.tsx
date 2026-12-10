import { useMemo, useState } from 'react'
import { Download, Printer } from 'lucide-react'
import { useStore } from '../lib/store'
import type { Incidencia } from '../lib/types'
import { colorAlertaHex, nombreClasif, ORDEN_ALERTA } from '../lib/matriz'
import { contarAlertas, contarPor, exportarCSV, fmtMin, haceDias, hoyISO, indicadores } from '../lib/utils'
import { Barra, Kpi, PageHeader } from '../components/ui'
import CalidadDatos from '../components/CalidadDatos'

type Dim = 'n1' | 'n2' | 'alerta' | 'estacion' | 'camara' | 'zona' | 'evaluador' | 'tipoAplicado'
const DIMS: [Dim, string][] = [['n1', 'Servicio'], ['n2', 'Categoría (N2)'], ['alerta', 'Alerta'], ['estacion', 'Estación'], ['camara', 'Cámara'], ['zona', 'Zona'], ['evaluador', 'Evaluador de operaciones'], ['tipoAplicado', 'Tipo aplicado']]

function Tabla({ rows, dim }: { rows: Incidencia[]; dim: Dim }) {
  const grupos = contarPor(rows, e => String(e[dim]))
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] text-sm">
        <thead className="bg-slate-50"><tr><th className="th">Grupo</th><th className="th">Total</th><th className="th">Abiertas</th><th className="th">En gestión</th><th className="th">Cerradas</th><th className="th">% evidencia</th><th className="th">Prom. cierre</th><th className="th">Mediana</th><th className="th">Alertas</th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {grupos.map(([g]) => {
            const r = rows.filter(e => String(e[dim]) === g)
            const k = indicadores(r)
            return (
              <tr key={g}>
                <td className="td max-w-[280px] truncate font-semibold" title={g}>{g}</td><td className="td tabular-nums">{k.total}</td>
                <td className="td tabular-nums">{k.abiertas}</td><td className="td tabular-nums">{k.enGestion}</td><td className="td tabular-nums">{k.cerradas}</td>
                <td className="td">{k.pctEvidencia}</td><td className="td whitespace-nowrap">{fmtMin(k.promCierre)}</td><td className="td whitespace-nowrap">{fmtMin(k.medCierre)}</td>
                <td className="td"><div className="flex h-2.5 w-36 overflow-hidden rounded-full bg-slate-100">{ORDEN_ALERTA.map(a => { const n = r.filter(x => x.alerta === a).length; return n ? <div key={a} style={{ width: `${(n / k.total) * 100}%`, background: colorAlertaHex(a) }} title={`${a}: ${n}`} /> : null })}</div></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function Reportes() {
  const { incidencias } = useStore()
  const [desde, setDesde] = useState(haceDias(30))
  const [hasta, setHasta] = useState(hoyISO())
  const [dim, setDim] = useState<Dim>('n1')
  const rows = useMemo(() => incidencias.filter(e => e.fecha >= desde && e.fecha <= hasta), [incidencias, desde, hasta])
  const k = indicadores(rows)
  const alertas = contarAlertas(rows)
  const porDia = contarPor(rows, e => e.fecha).sort((a, b) => a[0].localeCompare(b[0]))
  const maxD = Math.max(1, ...porDia.map(d => d[1]))
  const porHora = Array.from({ length: 24 }, (_, h) => rows.filter(e => Number(e.hora.slice(0, 2)) === h).length)
  const maxH = Math.max(1, ...porHora)
  const topCat = contarPor(rows, e => `${nombreClasif(e)} (${e.idCatalogo})`).slice(0, 10)

  return (
    <div className="space-y-6">
      <PageHeader kicker="Base del dashboard definida en la GUIA de la matriz" titulo="Reportes e indicadores">
        <button type="button" className="btn-secondary" onClick={() => exportarCSV(rows, `matriz-csc-ibarra-${desde}_${hasta}.csv`)}><Download className="h-4 w-4" /> CSV</button>
        <button type="button" className="btn-primary" onClick={() => window.print()}><Printer className="h-4 w-4" /> Imprimir</button>
      </PageHeader>

      <section className="card no-print grid gap-4 sm:grid-cols-3">
        <label className="block"><span className="label">Desde</span><input type="date" className="input" value={desde} onChange={e => setDesde(e.target.value)} /></label>
        <label className="block"><span className="label">Hasta</span><input type="date" className="input" value={hasta} onChange={e => setHasta(e.target.value)} /></label>
        <label className="block"><span className="label">Agrupar por</span><select className="input" value={dim} onChange={e => setDim(e.target.value as Dim)}>{DIMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
      </section>

      <section className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi label="Incidencias del período" valor={k.total} nota={`${porDia.length} días`} />
        <Kpi label="Abiertas / en gestión" valor={`${k.abiertas} / ${k.enGestion}`} />
        <Kpi label="Cerradas" valor={k.cerradas} nota={k.total ? Math.round((k.cerradas / k.total) * 100) + '% del total' : ''} />
        <Kpi label="Con evidencia" valor={k.pctEvidencia} nota={`${k.conEvidencia} registros`} />
        <Kpi label="Promedio hasta cierre" valor={fmtMin(k.promCierre)} nota="Desde el incidente, no desde el despacho" destacado />
        <Kpi label="Mediana hasta cierre" valor={fmtMin(k.medCierre)} destacado />
        <Kpi label="Alerta roja" valor={k.rojas} nota="Rojo + Roja" />
        <Kpi label="Cámaras con incidencias" valor={new Set(rows.map(r => r.camara)).size} />
      </section>

      <CalidadDatos rows={rows} />

      <section className="card p-0">
        <div className="border-b border-slate-100 px-5 py-3 text-sm font-bold uppercase tracking-wider text-slate-700">Conteos por {DIMS.find(d => d[0] === dim)?.[1].toLowerCase()}</div>
        <Tabla rows={rows} dim={dim} />
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="card">
          <div className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-700">Por alerta del catálogo</div>
          <div className="space-y-2.5">{alertas.map(([a, n]) => <Barra key={a} label={a} n={n} max={Math.max(...alertas.map(x => x[1]))} color={colorAlertaHex(a)} />)}</div>
          <div className="mb-3 mt-6 text-sm font-bold uppercase tracking-wider text-slate-700">Clasificaciones más frecuentes</div>
          <div className="space-y-2.5">{topCat.map(([c, n]) => <Barra key={c} label={c} n={n} max={topCat[0][1]} />)}</div>
        </div>
        <div className="card">
          <div className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-700">Incidencias por día</div>
          <div className="flex h-40 items-end gap-1 overflow-hidden" role="img" aria-label="Incidencias por día">
            {porDia.map(([d, n], i) => <div key={d} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1"><span className="text-[10px] font-semibold text-slate-600">{porDia.length <= 14 ? n : ''}</span><div className="w-full rounded-t bg-primary/85" style={{ height: `${(n / maxD) * 100}%` }} title={`${d}: ${n}`} /><span className="whitespace-nowrap text-[10px] text-slate-500">{porDia.length <= 14 || i % 5 === 0 ? `${d.slice(8)}/${d.slice(5, 7)}` : '\u00a0'}</span></div>)}
          </div>
          <div className="mb-4 mt-8 text-sm font-bold uppercase tracking-wider text-slate-700">Por hora del día</div>
          <div className="flex h-32 items-end gap-1" role="img" aria-label="Incidencias por hora">
            {porHora.map((n, h) => <div key={h} className="flex h-full flex-1 flex-col justify-end"><div className="w-full rounded-t bg-surface-dark/80" style={{ height: `${(n / maxH) * 100}%`, minHeight: n ? 3 : 0 }} title={`${h}:00 — ${n}`} /></div>)}
          </div>
          <div className="mt-1 flex justify-between text-[10px] text-slate-500"><span>00h</span><span>06h</span><span>12h</span><span>18h</span><span>23h</span></div>
        </div>
      </section>
    </div>
  )
}
