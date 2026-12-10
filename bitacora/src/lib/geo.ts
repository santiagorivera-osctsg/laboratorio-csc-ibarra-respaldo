/**
 * Barrio y zona a partir de coordenadas (RF-03).
 * Consulta la delimitación barrial oficial (src/data/barrios-ibarra.json, GeoJSON WGS84 generado por
 * scripts/importar_barrios.py). Fuera de los polígonos (parroquias rurales, periferia) toma el barrio y la zona
 * del poste del inventario más cercano.
 */
import barriosJson from '../data/barrios-ibarra.json'
import type { Camara } from './types'

type Anillo = number[][] // [lon, lat]
interface FeatureBarrio { geometry: { coordinates: Anillo[] }; properties: { barrio: string; zona: string; tipo: string } }
export const BARRIOS = (barriosJson as unknown as { features: FeatureBarrio[] }).features

export interface UbicacionGeo {
  barrio: string
  zona: string
  fuente: 'delimitación barrial' | 'inventario de cámaras' | ''
  distancia?: number // m al poste usado, cuando no hay polígono
}

// caja envolvente de cada polígono para descartar rápido
const CAJAS = BARRIOS.map(f => {
  const r = f.geometry.coordinates[0]
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const [x, y] of r) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y) }
  return [x0, y0, x1, y1]
})

function dentro(x: number, y: number, anillo: Anillo) {
  let c = false
  for (let i = 0, j = anillo.length - 1; i < anillo.length; j = i++) {
    const [xi, yi] = anillo[i], [xj, yj] = anillo[j]
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c
  }
  return c
}

/** Polígono de barrio que contiene el punto, o null */
export function barrioEn(lat: number, lon: number): FeatureBarrio['properties'] | null {
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null
  for (let k = 0; k < BARRIOS.length; k++) {
    const [x0, y0, x1, y1] = CAJAS[k]
    if (lon < x0 || lon > x1 || lat < y0 || lat > y1) continue
    const [ext, ...huecos] = BARRIOS[k].geometry.coordinates
    if (dentro(lon, lat, ext) && !huecos.some(h => dentro(lon, lat, h))) return BARRIOS[k].properties
  }
  return null
}

export const metros = (a: { lat: number; lon: number }, b: { lat: number; lon: number }) =>
  Math.hypot((a.lat - b.lat) * 110540, (a.lon - b.lon) * 111320 * Math.cos((a.lat * Math.PI) / 180))

/** Barrio y zona de unas coordenadas: polígono oficial; si no hay, el poste más cercano (≤ 1,5 km) */
export function ubicar(lat: number, lon: number, camaras: Camara[]): UbicacionGeo {
  const p = barrioEn(lat, lon)
  if (p) return { barrio: p.barrio, zona: p.zona, fuente: 'delimitación barrial' }
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || !camaras.length) return { barrio: '', zona: '', fuente: '' }
  let mejor = camaras[0], dm = Infinity
  for (const c of camaras) { const d = metros({ lat, lon }, c); if (d < dm) { dm = d; mejor = c } }
  if (dm > 1500) return { barrio: '', zona: '', fuente: '' }
  return { barrio: mejor.barrio ?? '', zona: mejor.sitio, fuente: 'inventario de cámaras', distancia: Math.round(dm) }
}
