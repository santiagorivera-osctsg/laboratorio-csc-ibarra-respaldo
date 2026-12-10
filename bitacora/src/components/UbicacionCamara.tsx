import { useMemo, useState } from 'react'
import { MapPin, Megaphone, Search } from 'lucide-react'
import type { Camara } from '../lib/types'
import { ubicar, type UbicacionGeo } from '../lib/geo'
import { Campo } from './ui'
import CamaraMapa, { LeyendaTipos, SelectorCamarasNodo, agruparNodos } from './CamaraMapa'

export interface PuntoCamara { camara: string; lat: string; lon: string; azimut: string }

/** Barrio y zona del punto (RF-03): se recalculan solos al cambiar la cámara o las coordenadas */
export function useBarrioZona(p: PuntoCamara, camaras: Camara[]): UbicacionGeo {
  return useMemo(() => (p.lat === '' || p.lon === '' ? { barrio: '', zona: '', fuente: '' } : ubicar(Number(p.lat), Number(p.lon), camaras)),
    [p.lat, p.lon, camaras])
}

const texto = (c: Camara) => `${c.codigo} ${c.nodo} ${c.barrio ?? ''} ${c.sitio} ${c.direccion ?? ''} ${c.referencia ?? ''}`.toLowerCase()

/**
 * Selección de poste y cámara sobre el mapa + coordenadas exactas del inventario (RF-02) + barrio y zona automáticos (RF-03).
 * `soloMegafono` limita la búsqueda a postes con megáfono (Registro de Megafonía).
 */
export default function UbicacionCamara({ camaras, valor, onChange, soloMegafono = false, alto = 260 }: {
  camaras: Camara[]; valor: PuntoCamara; onChange: (v: PuntoCamara) => void; soloMegafono?: boolean; alto?: number
}) {
  const [q, setQ] = useState('')
  const base = useMemo(() => {
    if (!soloMegafono) return camaras
    const conMeg = new Set(camaras.filter(c => c.megafono).map(c => c.nodo))
    return camaras.filter(c => conMeg.has(c.nodo))
  }, [camaras, soloMegafono])
  const filtradas = useMemo(() => (q.trim() ? base.filter(c => texto(c).includes(q.trim().toLowerCase())) : base), [base, q])
  const nodos = useMemo(() => [...agruparNodos(filtradas).entries()].sort(([a], [b]) => a.localeCompare(b)), [filtradas])
  const cam = camaras.find(c => c.codigo === valor.camara)
  const camsNodo = cam ? camaras.filter(c => c.nodo === cam.nodo) : []
  const geo = useBarrioZona(valor, camaras)

  const elegir = (codigo: string) => {
    const c = camaras.find(x => x.codigo === codigo)
    if (!c) return onChange({ ...valor, camara: '' })
    // coordenadas exactas del inventario: sin redondeo
    onChange({ camara: codigo, lat: String(c.lat), lon: String(c.lon), azimut: String(c.azimut) })
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <div className="min-w-[200px] flex-[1_1_200px]">
          <span className="label">Buscar poste</span>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Código, barrio, dirección…" value={q} onChange={e => setQ(e.target.value)} />
          </div>
        </div>
        <div className="min-w-[240px] flex-[1.4_1_240px]">
        <Campo label={`Nodo / poste (${nodos.length})`}>
          <select className="input" value={cam?.nodo ?? ''} onChange={e => {
            const cs = camaras.filter(c => c.nodo === e.target.value)
            elegir((cs.find(c => c.posicion === 'PTZ') ?? cs[0])?.codigo ?? '')
          }}>
            <option value="">Seleccione…</option>
            {cam && !nodos.some(([n]) => n === cam.nodo) && <option value={cam.nodo}>{cam.nodo} · {cam.barrio}</option>}
            {nodos.map(([n, cs]) => <option key={n} value={n}>{n} · {cs[0].barrio || cs[0].sitio}{cs.some(c => c.megafono) && !soloMegafono ? ' · megáfono' : ''}</option>)}
          </select>
        </Campo>
        </div>
      </div>
      {camsNodo.length > 0 && (
        <div>
          <span className="label">Cámara enfocada · {valor.camara}</span>
          <SelectorCamarasNodo camaras={camsNodo} seleccion={valor.camara} onSelect={elegir} />
        </div>
      )}
      <CamaraMapa camaras={filtradas} seleccion={valor.camara} onSelect={elegir} alto={alto} />
      <div className="flex flex-wrap items-center justify-between gap-2"><LeyendaTipos /><span className="text-[11px] text-slate-500">Clic en un nodo (PTZ) o en un sector (fija)</span></div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_6rem]">
        <Campo label="Latitud" auto><input type="number" step="any" min={-90} max={90} className="input" value={valor.lat} onChange={e => onChange({ ...valor, lat: e.target.value })} /></Campo>
        <Campo label="Longitud" auto><input type="number" step="any" min={-180} max={180} className="input" value={valor.lon} onChange={e => onChange({ ...valor, lon: e.target.value })} /></Campo>
        <Campo label="Azimut" auto><input type="number" min={0} max={359} className="input" value={valor.azimut} onChange={e => onChange({ ...valor, azimut: e.target.value })} /></Campo>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Campo label="Barrio" auto><div className="input min-h-[38px] bg-slate-50 font-semibold">{geo.barrio || '—'}</div></Campo>
        <Campo label="Zona" auto><div className="input min-h-[38px] bg-slate-50 font-semibold">{geo.zona || '—'}</div></Campo>
      </div>
      {(cam || geo.fuente) && (
        <p className="flex items-start gap-1.5 text-xs text-slate-500">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>
            {cam && <>{cam.codigo} · {cam.tipo}{cam.direccion ? ` · ${cam.direccion}` : ''}{cam.referencia ? ` (${cam.referencia})` : ''}{cam.propietario ? ` · ${cam.propietario}` : ''}. </>}
            {geo.fuente === 'delimitación barrial' && 'Barrio y zona según la delimitación barrial de Ibarra.'}
            {geo.fuente === 'inventario de cámaras' && `Fuera de la delimitación barrial: barrio y zona del poste más cercano del inventario (${geo.distancia} m).`}
            {cam?.megafono && <span className="ml-1 inline-flex items-center gap-1 font-semibold text-primary"><Megaphone className="h-3 w-3" />con megáfono</span>}
          </span>
        </p>
      )}
    </div>
  )
}
