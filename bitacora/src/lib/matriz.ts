/**
 * Reglas de «MATRIZ INCIDENCIAS V01» llevadas a la aplicación.
 * Cada función replica una fórmula del libro (se indica la celda de origen).
 */
import catalogoJson from '../data/catalogo-incidencias.json'
import type { CategoriaCatalogo, Detalle, Incidencia, TipoAplicado } from './types'

export const CATALOGO = catalogoJson as CategoriaCatalogo[]
export const SERVICIOS = [...new Set(CATALOGO.map(c => c.n1))].sort() // LISTAS!A2 = SORT(UNIQUE(Nivel 1))

const eq = (a: string, b: string) => a.trim().localeCompare(b.trim(), 'es', { sensitivity: 'accent' }) === 0 // GUIA: comparación sin distinguir mayúsculas

/** LISTAS!B2 · Nivel 2 dependiente */
export const opcionesNivel2 = (n1: string) => [...new Set(CATALOGO.filter(c => eq(c.n1, n1)).map(c => c.n2))].sort((a, b) => a.localeCompare(b, 'es'))
/** LISTAS!C2 · Nivel 3 dependiente */
export const opcionesNivel3 = (n1: string, n2: string) => [...new Set(CATALOGO.filter(c => eq(c.n1, n1) && eq(c.n2, n2)).map(c => c.n3))].sort((a, b) => a.localeCompare(b, 'es'))

/** FORMULARIO!J24 · ID de clasificación (coincidencia única de los tres niveles) */
export function buscarCategoria(n1: string, n2: string, n3: string): CategoriaCatalogo | null {
  const m = CATALOGO.filter(c => eq(c.n1, n1) && eq(c.n2, n2) && eq(c.n3, n3))
  return m.length === 1 ? m[0] : null
}
export const categoriaPorId = (id: string) => CATALOGO.find(c => c.id === id) ?? null

/** LISTAS!D2 · Tipos permitidos */
export const tiposPermitidos = (captura: string): TipoAplicado[] => captura === 'T1' ? ['T1'] : captura === 'T2/T3' ? ['T2', 'T3'] : []

/** FORMULARIO!B18 · Condición especial del catálogo */
export function condicionEspecial(cat: CategoriaCatalogo | null) {
  if (!cat) return ''
  if (cat.id === 'CAT-019') return 'T1 y rojo solo en casos de intentos autolíticos: confirmar criterio antes de guardar.'
  if (cat.alerta === 'Sin alerta en catálogo') return 'Alerta pendiente de definición por el responsable del catálogo.'
  return 'Sin condición adicional indicada en el catálogo.'
}

/** Detalle complementario aplica solo a SERVICIOS MUNICIPALES › Código Plata / Código Azul */
export const tipoDetalle = (n1: string, n2: string): 'plata' | 'azul' | null =>
  eq(n1, 'SERVICIOS MUNICIPALES') && eq(n2, 'Código Plata') ? 'plata' : eq(n1, 'SERVICIOS MUNICIPALES') && eq(n2, 'Código Azul') ? 'azul' : null

/** FORMULARIO!R24 · Resumen del detalle complementario */
export function resumenDetalle(n1: string, n2: string, d: Detalle, observaciones: string) {
  const td = tipoDetalle(n1, n2)
  if (!td) return ''
  const v = (x: number | null | undefined) => x !== undefined && x !== null && String(x) !== ''
  const partes: string[] = []
  if (v(d.total)) partes.push('Cantidad total: ' + d.total)
  if (td === 'azul') {
    const s = [v(d.mujeres) && 'Mujeres: ' + d.mujeres, v(d.hombres) && 'Hombres: ' + d.hombres, v(d.menores) && 'Menores: ' + d.menores,
      v(d.adultosMayores) && 'Adultos mayores: ' + d.adultosMayores, d.vulnerabilidad && 'Vulnerabilidad: ' + d.vulnerabilidad].filter(Boolean)
    if (s.length) partes.push(s.join(' | '))
  } else if (d.actitud) partes.push('Actitud: ' + d.actitud)
  if (observaciones.trim()) partes.push('Observaciones: ' + observaciones.trim())
  return partes.join(' | ')
}

/** Seguimiento sugerido por ID de catálogo (FORMULARIO!B20, SWITCH) */
export function seguimientoSugerido(id: string) {
  switch (id) {
    case 'CAT-555': return 'Seguimiento sugerido: verificar la ocupación del espacio público y su afectación al paso peatonal; coordinar con el responsable municipal según el protocolo aplicable y documentar la respuesta. No se presume una infracción ni un desalojo ejecutado.'
    case 'CAT-556': return 'Seguimiento sugerido: documentar las condiciones observables de vulnerabilidad y coordinar la valoración del equipo competente conforme al protocolo aplicable. No se presume intoxicación ni se confirma un traslado o desalojo.'
    case 'CAT-557': return 'Seguimiento sugerido: documentar la afectación observable al espacio público y coordinar la verificación territorial con el responsable competente. No se confirma intervención o desalojo.'
    case 'CAT-553': return 'Seguimiento sugerido: registrar cantidad y actitud observada, verificar la afectación al uso del espacio público y remitir al responsable territorial conforme al protocolo aplicable.'
    case 'CAT-554': return 'Seguimiento sugerido: registrar cantidad, actitud y punto vial; documentar la afectación observable a la circulación y coordinar la verificación con el responsable competente.'
    case 'CAT-558': case 'CAT-559': case 'CAT-560': case 'CAT-561': case 'CAT-562':
      return 'Seguimiento sugerido: documentar el punto afectado y el impacto observable en el espacio público; comunicar al responsable competente y registrar la atención y el cierre cuando se confirmen.'
    default: return 'Seguimiento sugerido: completar la ubicación y los hechos observables, comunicar la incidencia al responsable competente según el protocolo aplicable y documentar las actuaciones y su resultado cuando sean confirmados.'
  }
}

export type BorradorIncidencia = Pick<Incidencia, 'fecha' | 'hora' | 'estacion' | 'evaluador' | 'camara' | 'lat' | 'lon' | 'azimut' | 'n1' | 'n2' | 'n3' | 'verificada' | 'autolitico' | 'detalle' | 'observaciones' | 'evidenciaArchivo' | 'evidenciaUbicacion'> & { tipoAplicado: TipoAplicado | '' }

const fmtF = (f: string) => f ? f.split('-').reverse().join('/') : ''
const fmtC = (n: number | null | undefined) => (n === null || n === undefined || Number.isNaN(n)) ? 'pendiente' : n.toFixed(6).replace('.', ',')

/** FORMULARIO!B20 · Descripción automática de la incidencia */
export function descripcionAutomatica(b: BorradorIncidencia) {
  const cat = buscarCategoria(b.n1, b.n2, b.n3)
  if (!cat) return ''
  const r24 = resumenDetalle(b.n1, b.n2, b.detalle, b.observaciones)
  const lineas = [
    `CLASIFICACIÓN: ${b.n3}. Servicio: ${b.n1}. Categoría: ${b.n2}.`,
    'VERIFICACIÓN: ' + (b.verificada ? 'confirmada por el evaluador en el formulario; alcance limitado a los datos registrados.' : 'pendiente de confirmación por el evaluador.'),
    `FECHA Y HORA DEL INCIDENTE: ${b.fecha ? fmtF(b.fecha) : 'fecha pendiente'} · ${b.hora || 'hora pendiente'}.`,
    `PUNTO DE OBSERVACIÓN: estación ${b.estacion || 'pendiente'}; cámara ${b.camara || 'pendiente'}; latitud ${fmtC(b.lat)}; longitud ${fmtC(b.lon)}; azimut ${Number.isFinite(b.azimut) ? b.azimut + '°' : 'pendiente'}.`,
    `EVALUADOR DE OPERACIONES: ${b.evaluador || 'pendiente'}.`,
    `ALERTA DEL CATÁLOGO: ${cat.alerta}. Captura aplicada: ${b.tipoAplicado || 'pendiente'}.`,
    r24 ? 'DETALLE REGISTRADO: ' + r24 : b.observaciones.trim() ? 'OBSERVACIONES DEL EVALUADOR: ' + b.observaciones.trim() : 'HECHOS OBSERVABLES: pendientes de descripción por el evaluador en observaciones complementarias.',
    'EVIDENCIA: ' + (b.evidenciaArchivo || 'archivo no registrado') + (b.evidenciaUbicacion ? '; ubicación: ' + b.evidenciaUbicacion : '; ubicación pendiente') + '.',
    seguimientoSugerido(cat.id),
    'ACTUACIONES Y RESULTADO: no confirmados por este formulario; registrar en observaciones los datos verificados, la coordinación y el resultado real.',
  ]
  return lineas.join('\n')
}

export type NivelEstado = 'listo' | 'aviso' | 'pendiente' | 'error'

/** FORMULARIO!B28 + validaciones de GuardarIncidencia · estado del formulario */
export function estadoFormulario(b: BorradorIncidencia, existentes: Incidencia[]): { nivel: NivelEstado; texto: string; motivos: string[] } {
  const cat = buscarCategoria(b.n1, b.n2, b.n3)
  if (cat && existentes.some(e => e.fecha === b.fecha && e.hora === b.hora && e.estacion === b.estacion && e.camara === b.camara && e.idCatalogo === cat.id))
    return { nivel: 'error', texto: 'YA GUARDADO EN MATRIZ · No repetir el registro', motivos: ['Ya existe una incidencia con la misma fecha, hora, estación, cámara y clasificación.'] }
  if (!cat) return { nivel: 'error', texto: 'REVISAR: selecciones de niveles incompatibles', motivos: ['Seleccione Nivel 1 → Nivel 2 → Nivel 3 de forma compatible con el catálogo.'] }
  const faltan: string[] = []
  if (!b.fecha) faltan.push('Fecha del incidente')
  if (!b.hora) faltan.push('Hora del incidente')
  if (!b.estacion) faltan.push('Estación')
  if (!b.evaluador) faltan.push('Evaluador de operaciones')
  if (!b.camara) faltan.push('Cámara enfocada')
  if (!Number.isFinite(b.lat) || b.lat < -90 || b.lat > 90) faltan.push('Latitud (−90 a 90)')
  if (!Number.isFinite(b.lon) || b.lon < -180 || b.lon > 180) faltan.push('Longitud (−180 a 180)')
  if (!b.tipoAplicado) faltan.push('Tipo de captura aplicado')
  if (faltan.length) return { nivel: 'pendiente', texto: 'INCOMPLETO: completar los campos obligatorios', motivos: faltan }
  if (!b.verificada) return { nivel: 'pendiente', texto: 'PENDIENTE: confirmar incidencia verificada', motivos: ['Marque «Incidencia verificada = Sí».'] }
  if (!tiposPermitidos(cat.captura).includes(b.tipoAplicado as TipoAplicado)) return { nivel: 'error', texto: 'REVISAR: tipo aplicado no permitido', motivos: [`El catálogo permite ${cat.captura}.`] }
  if (cat.id === 'CAT-019' && !b.autolitico) return { nivel: 'pendiente', texto: 'PENDIENTE: confirmar criterio autolítico', motivos: ['CAT-019 exige confirmar el criterio autolítico.'] }
  if (!!b.evidenciaArchivo.trim() !== !!b.evidenciaUbicacion.trim()) return { nivel: 'pendiente', texto: 'PENDIENTE: evidencia incompleta', motivos: ['Evidencia opcional: complete tanto el nombre como la ubicación, o deje ambos vacíos.'] }
  if (cat.alerta === 'Sin alerta en catálogo') return { nivel: 'aviso', texto: 'LISTO con alerta pendiente en catálogo', motivos: [] }
  return { nivel: 'listo', texto: 'LISTO PARA GUARDAR', motivos: [] }
}

/** Colores de alerta (Rojo y Roja se muestran igual, pero se conserva el texto exacto del catálogo) */
export function claseAlerta(alerta: string) {
  switch (alerta) {
    case 'Rojo': case 'Roja': return 'bg-red-600 text-white'
    case 'Naranja': return 'bg-orange-500 text-white'
    case 'Amarilla': return 'bg-yellow-300 text-yellow-950'
    case 'Verde': return 'bg-emerald-600 text-white'
    case 'Azul': return 'bg-blue-600 text-white'
    default: return 'bg-slate-200 text-slate-700'
  }
}
export const ORDEN_ALERTA = ['Rojo', 'Roja', 'Naranja', 'Amarilla', 'Verde', 'Azul', 'Sin alerta en catálogo']
export const colorAlertaHex = (a: string) => ({ Rojo: '#dc2626', Roja: '#dc2626', Naranja: '#f97316', Amarilla: '#facc15', Verde: '#059669', Azul: '#2563eb' } as Record<string, string>)[a] ?? '#94a3b8'

/** Mes del incidente y tiempo hasta cierre (min) · columnas calculadas de MATRIZ */
export function tiempoCierreMin(i: Pick<Incidencia, 'fecha' | 'hora' | 'cierre'>): number | null {
  if (!i.cierre) return null
  const ini = new Date(`${i.fecha}T${i.hora}`).getTime()
  const fin = new Date(i.cierre).getTime()
  if (fin < ini) return null
  return Math.round(((fin - ini) / 60000) * 10) / 10
}

/** Nombre legible: si el catálogo no tiene nivel 3 («Sin desglose (nivel 2)»), se muestra el nivel 2 */
export const nombreClasif = (i: { n2: string; n3: string }) => (i.n3.startsWith('Sin desglose') ? i.n2 : i.n3)
