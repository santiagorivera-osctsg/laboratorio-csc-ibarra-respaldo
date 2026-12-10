import { useEffect, useMemo, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { Camara } from '../lib/types'

const COLOR_POS: Record<string, string> = { PTZ: '#b3121f', F1: '#2563eb', F2: '#f97316', F3: '#059669' }
const COLOR_LPR = '#7c3aed'
export const colorCamara = (c: Pick<Camara, 'posicion' | 'tipo'>) => c.tipo === 'Lectura de placas' ? COLOR_LPR : COLOR_POS[c.posicion] ?? (c.tipo === 'Domo PTZ' ? '#b3121f' : '#64748b')

/** Polígono del campo de visión: sector de `fov` grados centrado en `azimut`, de radio `r` metros */
export function conoVision(c: Pick<Camara, 'lat' | 'lon' | 'azimut' | 'fov'>, r = 60): L.LatLngExpression[] {
  const kx = 111320 * Math.cos((c.lat * Math.PI) / 180), ky = 110540
  const fov = Math.min(c.fov, 359.9)
  const pts: L.LatLngExpression[] = c.fov >= 360 ? [] : [[c.lat, c.lon]]
  const pasos = c.fov >= 360 ? 36 : 14
  for (let i = 0; i <= pasos; i++) {
    const a = ((c.azimut - fov / 2 + (fov * i) / pasos) * Math.PI) / 180
    pts.push([c.lat + (Math.cos(a) * r) / ky, c.lon + (Math.sin(a) * r) / kx])
  }
  return pts
}

/** Agrupa las cámaras por nodo (arreglo en la misma coordenada) */
export function agruparNodos(camaras: Camara[]) {
  const m = new Map<string, Camara[]>()
  camaras.forEach(c => { const k = c.nodo || c.codigo; m.set(k, [...(m.get(k) ?? []), c]) })
  return m
}

interface Props {
  camaras: Camara[]
  seleccion?: string | null // código de cámara
  onSelect?: (codigo: string) => void
  alto?: number | string
  conos?: 'todos' | 'seleccion'
  conteo?: Record<string, number> // incidencias por nodo
}

export default function CamaraMapa({ camaras, seleccion, onSelect, alto = 360, conos = 'seleccion', conteo }: Props) {
  const div = useRef<HTMLDivElement>(null)
  const mapa = useRef<L.Map | null>(null)
  const capa = useRef<L.LayerGroup | null>(null)
  const cb = useRef(onSelect)
  cb.current = onSelect
  const nodos = useMemo(() => agruparNodos(camaras), [camaras])
  const camSel = camaras.find(c => c.codigo === seleccion)

  useEffect(() => {
    if (!div.current || mapa.current) return
    const m = L.map(div.current, { zoomControl: true }).setView([0.345, -78.13], 13)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(m)
    capa.current = L.layerGroup().addTo(m)
    mapa.current = m
    // al plegar el menú lateral o cambiar la grilla, el mapa se reajusta al nuevo ancho
    const ro = new ResizeObserver(() => m.invalidateSize())
    ro.observe(div.current)
    return () => { ro.disconnect(); m.remove(); mapa.current = null }
  }, [])

  useEffect(() => {
    const g = capa.current
    if (!g) return
    g.clearLayers()
    nodos.forEach((cams, nodo) => {
      const c0 = cams[0]
      const nodoSel = camSel?.nodo === nodo
      if (conos === 'todos' || nodoSel) {
        // primero el alcance del PTZ (círculo punteado), luego los sectores de las fijas
        ;[...cams].sort((a, b) => b.fov - a.fov).forEach(c => {
          const sel = c.codigo === seleccion
          const color = colorCamara(c)
          const ptz = c.fov >= 360
          const poly = L.polygon(conoVision(c, ptz ? (nodoSel ? 110 : 70) : (nodoSel ? 85 : 55)), {
            color, weight: sel ? 3 : 1, dashArray: ptz ? '4 4' : undefined,
            fillColor: color, fillOpacity: ptz ? (sel ? 0.12 : 0.03) : (sel ? 0.45 : nodoSel ? 0.22 : 0.14),
          })
          poly.bindTooltip(`<b>${c.codigo}</b> · ${c.posicion}<br>${c.tipo} · az ${c.azimut}° · FOV ${c.fov}°`, { sticky: true })
          poly.on('click', () => cb.current?.(c.codigo))
          poly.addTo(g)
        })
      }
      const n = conteo?.[nodo]
      const mk = L.circleMarker([c0.lat, c0.lon], { radius: nodoSel ? 9 : 5 + Math.min(4, (n ?? 0) / 3), color: nodoSel ? '#e4132a' : '#fff', weight: 2, fillColor: '#1f2429', fillOpacity: 1 })
      mk.bindTooltip(`<b>${nodo}</b> · ${c0.barrio ? c0.barrio + ' · ' : ''}${c0.sitio}${c0.direccion ? '<br>' + c0.direccion : ''}<br>${cams.length} cámaras: ${cams.map(c => c.posicion).join(' · ')}${cams.some(c => c.megafono) ? '<br>🔊 con megáfono' : ''}${n !== undefined ? `<br>${n} incidencias` : ''}`, { direction: 'top' })
      mk.on('click', () => cb.current?.((cams.find(c => c.posicion === 'PTZ') ?? c0).codigo))
      mk.addTo(g)
    })
  }, [nodos, seleccion, camSel?.nodo, conos, conteo])

  useEffect(() => {
    if (camSel && mapa.current) mapa.current.setView([camSel.lat, camSel.lon], Math.max(mapa.current.getZoom(), 17), { animate: true })
  }, [camSel?.nodo]) // eslint-disable-line react-hooks/exhaustive-deps

  return <div ref={div} className="z-0 w-full overflow-hidden rounded-xl border border-slate-200" style={{ height: alto }} role="application" aria-label="Mapa de nodos y cámaras de videovigilancia de Ibarra" />
}

export function LeyendaTipos() {
  return (
    <div className="flex flex-wrap gap-3 text-xs text-slate-600">
      <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full border-2 border-dashed" style={{ borderColor: COLOR_POS.PTZ }} />PTZ (360°)</span>
      {(['F1', 'F2', 'F3'] as const).map(p => <span key={p} className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: COLOR_POS[p] }} />Fija {p.slice(1)}</span>)}
      <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: COLOR_LPR }} />LPR</span>
      <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-surface-dark" />Nodo</span>
    </div>
  )
}

/** Botones para elegir la cámara dentro del nodo (arreglo) */
export function SelectorCamarasNodo({ camaras, seleccion, onSelect, conteo }: { camaras: Camara[]; seleccion: string; onSelect: (c: string) => void; conteo?: Record<string, number> }) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {camaras.map(c => {
        const on = c.codigo === seleccion
        return (
          <button key={c.codigo} type="button" aria-pressed={on} onClick={() => onSelect(c.codigo)}
            className={`rounded-lg border px-2 py-2 text-left text-xs transition-colors ${on ? 'border-primary bg-primary-soft' : 'border-slate-200 hover:border-primary/40'}`}>
            <span className="flex items-center gap-1.5 font-bold text-slate-800"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: colorCamara(c) }} />{c.posicion}</span>
            <span className="block text-slate-500">{c.tipo === 'Domo PTZ' ? 'PTZ 360°' : `${c.tipo === 'Lectura de placas' ? 'LPR · ' : ''}az ${c.azimut}° · ${c.fov}°`}</span>
            {conteo && <span className="block text-[10px] text-slate-400">{conteo[c.codigo] ?? 0} incid.</span>}
          </button>
        )
      })}
    </div>
  )
}
