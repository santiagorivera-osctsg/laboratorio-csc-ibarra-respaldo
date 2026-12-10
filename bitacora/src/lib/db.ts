/**
 * Acceso a Supabase (proyecto dedicado de la bitácora del CESC Ibarra).
 * Si VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY no están definidas, la app funciona en modo local (localStorage).
 */
import { createClient, type SupabaseClient } from '@supabase/supabase-js'
import type { Camara, Catalogos, Incidencia, RegistroMegafonia, Rol, Turno } from './types'

const valida = (v: unknown) => (typeof v === 'string' && v && !v.includes('SENSITIVE') ? v : undefined)
const URL_ = valida(import.meta.env.VITE_SUPABASE_URL) ?? valida(import.meta.env.NEXT_PUBLIC_SUPABASE_URL)
const KEY_ = valida(import.meta.env.VITE_SUPABASE_ANON_KEY) ?? valida(import.meta.env.NEXT_PUBLIC_SUPABASE_ANON_KEY) ?? valida(import.meta.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY)

export const supabase: SupabaseClient | null = URL_ && KEY_ ? createClient(URL_, KEY_, { auth: { persistSession: true, storageKey: 'csc-ibarra-auth' } }) : null
export const modoNube = !!supabase

// ───────────── Conversión fila ↔ modelo ─────────────
type FilaInc = Record<string, unknown>

export const incAFila = (i: Partial<Incidencia>): FilaInc => ({
  id: i.id, fecha: i.fecha, hora: i.hora, estacion: i.estacion, evaluador: i.evaluador, camara: i.camara, zona: i.zona, barrio: i.barrio,
  lat: i.lat, lon: i.lon, azimut: i.azimut, fov: i.fov, n1: i.n1, n2: i.n2, n3: i.n3, id_catalogo: i.idCatalogo,
  captura: i.captura, tipo_aplicado: i.tipoAplicado, alerta: i.alerta, verificada: i.verificada, autolitico: i.autolitico,
  detalle: i.detalle, observaciones: i.observaciones, descripcion: i.descripcion, evidencia_archivo: i.evidenciaArchivo,
  evidencia_ubicacion: i.evidenciaUbicacion, evidencia_img: i.evidenciaImg, registro: i.registro, estado: i.estado,
  cierre: i.cierre, turno_id: i.turnoId, traza: i.traza, sintetico: i.sintetico,
})

const ts = (v: unknown) => (v ? String(v).slice(0, 19) : null)
export const filaAInc = (r: FilaInc): Incidencia => ({
  id: r.id as string, fecha: r.fecha as string, hora: String(r.hora).slice(0, 8), estacion: r.estacion as string,
  evaluador: r.evaluador as string, camara: r.camara as string, zona: r.zona as string, barrio: (r.barrio ?? '') as string, lat: Number(r.lat), lon: Number(r.lon),
  azimut: Number(r.azimut), fov: Number(r.fov), n1: r.n1 as string, n2: r.n2 as string, n3: r.n3 as string,
  idCatalogo: r.id_catalogo as string, captura: r.captura as string, tipoAplicado: r.tipo_aplicado as Incidencia['tipoAplicado'],
  alerta: r.alerta as string, verificada: !!r.verificada, autolitico: !!r.autolitico, detalle: (r.detalle ?? {}) as Incidencia['detalle'],
  observaciones: (r.observaciones ?? '') as string, descripcion: r.descripcion as string, evidenciaArchivo: (r.evidencia_archivo ?? '') as string,
  evidenciaUbicacion: (r.evidencia_ubicacion ?? '') as string, evidenciaImg: (r.evidencia_img ?? null) as string | null,
  registro: ts(r.registro)!, estado: r.estado as Incidencia['estado'], cierre: ts(r.cierre), turnoId: (r.turno_id ?? null) as string | null,
  traza: (r.traza ?? []) as Incidencia['traza'], sintetico: !!r.sintetico,
})

export const turnoAFila = (t: Turno) => ({ id: t.id, nombre: t.nombre, fecha: t.fecha, inicio: t.inicio, fin: t.fin, supervisor: t.supervisor, evaluadores: t.evaluadores, novedades: t.novedades, recibe: t.recibe, estado: t.estado })
export const filaATurno = (r: FilaInc): Turno => ({
  id: r.id as string, nombre: r.nombre as Turno['nombre'], fecha: r.fecha as string, inicio: ts(r.inicio)!, fin: ts(r.fin),
  supervisor: r.supervisor as string, evaluadores: (r.evaluadores ?? []) as string[], novedades: (r.novedades ?? '') as string,
  recibe: (r.recibe ?? '') as string, estado: r.estado as Turno['estado'],
})

export const megAFila = (m: RegistroMegafonia) => ({
  id: m.id, tipo_evento: m.tipoEvento, fecha: m.fecha, hora: m.hora, estacion: m.estacion, evaluador: m.evaluador, camara: m.camara,
  lat: m.lat, lon: m.lon, barrio: m.barrio, zona: m.zona, script: m.script, veces: m.veces, satisfactorio: m.satisfactorio,
  llego_unidad: m.llegoUnidad, resuelto_unidad: m.resueltoUnidad, observaciones: m.observaciones, registro: m.registro,
  turno_id: m.turnoId, sintetico: !!m.sintetico,
})
export const filaAMeg = (r: FilaInc): RegistroMegafonia => ({
  id: r.id as string, tipoEvento: 'Alerta de Prevención', fecha: r.fecha as string, hora: String(r.hora).slice(0, 8),
  estacion: r.estacion as string, evaluador: r.evaluador as string, camara: r.camara as string, lat: Number(r.lat), lon: Number(r.lon),
  barrio: (r.barrio ?? '') as string, zona: (r.zona ?? '') as string, script: r.script as string, veces: Number(r.veces),
  satisfactorio: !!r.satisfactorio, llegoUnidad: !!r.llego_unidad, resueltoUnidad: !!r.resuelto_unidad,
  observaciones: (r.observaciones ?? '') as string, registro: ts(r.registro)!, turnoId: (r.turno_id ?? null) as string | null, sintetico: !!r.sintetico,
})

// ───────────── Lectura ─────────────
async function todas<T>(tabla: string, orden: string, asc = true): Promise<T[]> {
  const out: T[] = []
  for (let desde = 0; ; desde += 1000) {
    const { data, error } = await supabase!.from(tabla).select('*').order(orden, { ascending: asc }).range(desde, desde + 999)
    if (error) throw new Error(`${tabla}: ${error.message}`)
    out.push(...(data as T[]))
    if (!data || data.length < 1000) return out
  }
}

export async function cargarTodo(): Promise<{ incidencias: Incidencia[]; turnos: Turno[]; megafonia: RegistroMegafonia[]; catalogos: Catalogos }> {
  const [inc, tur, cam, usr, est, lis, meg] = await Promise.all([
    todas<FilaInc>('incidencias', 'registro', false), todas<FilaInc>('turnos', 'inicio', false),
    todas<Camara>('camaras', 'codigo'), todas<{ nombre: string; rol: Rol; activo: boolean }>('usuarios', 'nombre'),
    todas<{ nombre: string }>('estaciones', 'orden'), todas<{ tipo: string; valor: string }>('listas', 'orden'),
    todas<FilaInc>('megafonia', 'registro', false),
  ])
  const incidencias = inc.map(filaAInc).sort((a, b) => (b.fecha + b.hora).localeCompare(a.fecha + a.hora))
  return {
    incidencias, turnos: tur.map(filaATurno),
    megafonia: meg.map(filaAMeg).sort((a, b) => (b.fecha + b.hora).localeCompare(a.fecha + a.hora)),
    catalogos: {
      camaras: cam.map(c => ({ ...c, lat: Number(c.lat), lon: Number(c.lon) })),
      usuarios: usr.filter(u => u.activo !== false).map(u => ({ nombre: u.nombre, rol: u.rol })),
      estaciones: est.map(e => e.nombre),
      actitudes: lis.filter(l => l.tipo === 'actitud').map(l => l.valor),
      vulnerabilidad: lis.filter(l => l.tipo === 'vulnerabilidad').map(l => l.valor),
      scriptsMegafonia: lis.filter(l => l.tipo === 'script_megafonia').map(l => l.valor),
    },
  }
}

// ───────────── Escritura ─────────────
const ok = ({ error }: { error: { message: string } | null }, que: string) => { if (error) throw new Error(`${que}: ${error.message}`) }

export const dbInsertarIncidencia = async (i: Incidencia) => ok(await supabase!.from('incidencias').insert(incAFila(i)), 'Guardar incidencia')
export const dbActualizarIncidencia = async (id: string, cambios: Partial<Incidencia>) => {
  const parcial = Object.fromEntries(Object.entries(incAFila(cambios)).filter(([k, v]) => v !== undefined && k !== 'id'))
  ok(await supabase!.from('incidencias').update(parcial).eq('id', id), 'Actualizar incidencia')
}
export const dbBorrarIncidencia = async (id: string) => ok(await supabase!.from('incidencias').delete().eq('id', id), 'Borrar incidencia')
export const dbInsertarMegafonia = async (m: RegistroMegafonia) => ok(await supabase!.from('megafonia').insert(megAFila(m)), 'Guardar registro de megafonía')
export const dbBorrarMegafonia = async (id: string) => ok(await supabase!.from('megafonia').delete().eq('id', id), 'Borrar registro de megafonía')
export const dbGuardarTurno = async (t: Turno) => ok(await supabase!.from('turnos').upsert(turnoAFila(t)), 'Guardar turno')

/** Sincroniza los catálogos operativos: upsert de lo presente y baja de lo eliminado */
export async function dbGuardarCatalogos(c: Catalogos, antes: Catalogos) {
  const quitar = async (tabla: string, col: string, viejos: string[], nuevos: string[]) => {
    const fuera = viejos.filter(v => !nuevos.includes(v))
    if (fuera.length) ok(await supabase!.from(tabla).delete().in(col, fuera), `Quitar de ${tabla}`)
  }
  ok(await supabase!.from('camaras').upsert(c.camaras), 'Guardar cámaras')
  await quitar('camaras', 'codigo', antes.camaras.map(x => x.codigo), c.camaras.map(x => x.codigo))
  ok(await supabase!.from('usuarios').upsert(c.usuarios.map(u => ({ ...u, activo: true }))), 'Guardar usuarios')
  const fueraU = antes.usuarios.map(u => u.nombre).filter(n => !c.usuarios.some(u => u.nombre === n))
  if (fueraU.length) ok(await supabase!.from('usuarios').update({ activo: false }).in('nombre', fueraU), 'Desactivar usuarios')
  ok(await supabase!.from('estaciones').upsert(c.estaciones.map((nombre, orden) => ({ nombre, orden }))), 'Guardar estaciones')
  await quitar('estaciones', 'nombre', antes.estaciones, c.estaciones)
  for (const [tipo, nuevos, viejos] of [['actitud', c.actitudes, antes.actitudes], ['vulnerabilidad', c.vulnerabilidad, antes.vulnerabilidad], ['script_megafonia', c.scriptsMegafonia, antes.scriptsMegafonia ?? []]] as const) {
    ok(await supabase!.from('listas').upsert(nuevos.map((valor, orden) => ({ tipo, valor, orden }))), 'Guardar listas')
    const fuera = viejos.filter(v => !nuevos.includes(v))
    if (fuera.length) ok(await supabase!.from('listas').delete().eq('tipo', tipo).in('valor', fuera), 'Quitar de listas')
  }
}

// ───────────── Evidencias (Storage) ─────────────
export async function subirEvidencia(id: string, dataUrl: string): Promise<string> {
  const blob = await (await fetch(dataUrl)).blob()
  const ruta = `${id}.jpg`
  ok(await supabase!.storage.from('evidencias').upload(ruta, blob, { contentType: 'image/jpeg', upsert: true }), 'Subir evidencia')
  return 'storage:' + ruta
}
const cacheUrls = new Map<string, string>()
export async function urlEvidencia(src: string): Promise<string | null> {
  if (!src.startsWith('storage:')) return src
  if (!supabase) return null
  const ruta = src.slice(8)
  if (cacheUrls.has(ruta)) return cacheUrls.get(ruta)!
  const { data } = await supabase.storage.from('evidencias').createSignedUrl(ruta, 3600)
  if (data?.signedUrl) cacheUrls.set(ruta, data.signedUrl)
  return data?.signedUrl ?? null
}
