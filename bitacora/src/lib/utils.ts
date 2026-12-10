import type { Incidencia } from './types'
import { ORDEN_ALERTA, tiempoCierreMin } from './matriz'

const p2 = (n: number) => String(n).padStart(2, '0')

/** ISO local sin zona (YYYY-MM-DDTHH:MM:SS) — la sala opera en hora de Ecuador (UTC−5) */
export function ahoraISO() {
  const d = new Date()
  return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`
}
export const hoyISO = () => ahoraISO().slice(0, 10)
export const horaActual = () => ahoraISO().slice(11, 19)
export function haceDias(n: number) { const d = new Date(); d.setDate(d.getDate() - n); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}` }

export function fmtFecha(iso: string | null) {
  if (!iso) return '—'
  const [y, m, d] = iso.slice(0, 10).split('-')
  return `${d}/${m}/${y}`
}
export const fmtFechaHora = (iso: string | null) => (iso ? fmtFecha(iso) + ' ' + iso.slice(11, 19) : '—')
export const fmtMin = (m: number | null) => (m === null ? '—' : m < 60 ? `${m.toFixed(1)} min` : `${Math.floor(m / 60)} h ${Math.round(m % 60)} min`)
export const fmtCoord = (n: number) => n.toFixed(6)

export function mediana(xs: number[]) {
  if (!xs.length) return null
  const s = [...xs].sort((a, b) => a - b)
  const m = Math.floor(s.length / 2)
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
}

/** Indicadores de la GUIA («Base para el futuro dashboard») */
export function indicadores(rows: Incidencia[]) {
  const t = rows.map(tiempoCierreMin).filter((x): x is number => x !== null)
  const prom = t.length ? t.reduce((a, b) => a + b, 0) / t.length : null
  const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) + '%' : '—')
  const conEv = rows.filter(r => r.evidenciaArchivo).length
  return {
    total: rows.length,
    abiertas: rows.filter(r => r.estado === 'Abierta').length,
    enGestion: rows.filter(r => r.estado === 'En gestión').length,
    cerradas: rows.filter(r => r.estado === 'Cerrada').length,
    rojas: rows.filter(r => r.alerta === 'Rojo' || r.alerta === 'Roja').length,
    conEvidencia: conEv, pctEvidencia: pct(conEv, rows.length),
    promCierre: prom, medCierre: mediana(t),
  }
}

export function contarPor(rows: Incidencia[], fn: (e: Incidencia) => string) {
  const m = new Map<string, number>()
  rows.forEach(r => m.set(fn(r), (m.get(fn(r)) ?? 0) + 1))
  return [...m.entries()].sort((a, b) => b[1] - a[1])
}
export const contarAlertas = (rows: Incidencia[]) => ORDEN_ALERTA.map(a => [a, rows.filter(r => r.alerta === a).length] as const).filter(([, n]) => n > 0)

/** Exporta con las 24 columnas de RegistroIncidencias (MATRIZ) + azimut y zona de la cámara */
export function exportarCSV(rows: Incidencia[], nombre = 'matriz-incidencias-csc-ibarra.csv') {
  const cols: [string, (e: Incidencia) => string | number][] = [
    ['ID incidencia', e => e.id], ['Fecha incidente', e => fmtFecha(e.fecha)], ['Hora incidente', e => e.hora], ['Estación', e => e.estacion],
    ['Evaluador de operaciones', e => e.evaluador], ['Cámara', e => e.camara], ['Latitud', e => fmtCoord(e.lat)], ['Longitud', e => fmtCoord(e.lon)],
    ['Nivel 1', e => e.n1], ['Nivel 2', e => e.n2], ['Nivel 3', e => e.n3], ['Captura catálogo', e => e.captura], ['Tipo aplicado', e => e.tipoAplicado],
    ['Alerta catálogo', e => e.alerta], ['Verificada', e => (e.verificada ? 'Sí' : 'No')], ['Descripción', e => e.descripcion],
    ['Archivo evidencia', e => e.evidenciaArchivo], ['Ubicación evidencia', e => e.evidenciaUbicacion], ['ID catálogo', e => e.idCatalogo],
    ['Fecha hora registro', e => fmtFechaHora(e.registro)], ['Estado', e => e.estado], ['Fecha hora cierre', e => fmtFechaHora(e.cierre)],
    ['Mes incidente', e => e.fecha.slice(0, 7)], ['Tiempo cierre min', e => tiempoCierreMin(e)?.toFixed(1) ?? ''],
    ['Azimut cámara (°)', e => e.azimut], ['Zona cámara', e => e.zona], ['Barrio', e => e.barrio ?? ''],
  ]
  const esc = (v: string | number) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = '﻿' + [cols.map(c => esc(c[0])).join(';'), ...rows.map(r => cols.map(c => esc(c[1](r))).join(';'))].join('\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url; a.download = nombre; a.click()
  URL.revokeObjectURL(url)
}

/** Reduce el fotograma a máx. 1280 px JPEG para no saturar el almacenamiento */
export function comprimirImagen(file: File, max = 1280): Promise<string> {
  return new Promise((res, rej) => {
    const r = new FileReader()
    r.onerror = rej
    r.onload = () => {
      const img = new Image()
      img.onerror = rej
      img.onload = () => {
        const k = Math.min(1, max / Math.max(img.width, img.height))
        const c = document.createElement('canvas')
        c.width = Math.round(img.width * k); c.height = Math.round(img.height * k)
        c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height)
        res(c.toDataURL('image/jpeg', 0.8))
      }
      img.src = r.result as string
    }
    r.readAsDataURL(file)
  })
}
