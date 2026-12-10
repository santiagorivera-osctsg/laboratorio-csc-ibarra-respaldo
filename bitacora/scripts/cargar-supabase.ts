/**
 * Carga inicial de la base Supabase de la bitácora (usa la clave service_role; nunca en el navegador).
 *   npx tsx scripts/cargar-supabase.ts            → catálogo, cámaras, listas, usuarios, estaciones (+ bitácora si está vacía)
 *   npx tsx scripts/cargar-supabase.ts --demo      → además reemplaza turnos e incidencias por 7 días de ejemplo
 *   npx tsx scripts/cargar-supabase.ts --sala <correo> <clave>  → crea/actualiza la cuenta de acceso de sala
 * Lee VITE_SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY de .env.local.
 */
process.env.TZ = 'America/Guayaquil' // la sala opera en hora de Ecuador; el build de Vercel corre en UTC
import { readFileSync } from 'node:fs'
import { createClient } from '@supabase/supabase-js'
import catalogo from '../src/data/catalogo-incidencias.json'
import { CATALOGOS_INICIALES, generarBitacora, generarMegafonia } from '../src/lib/seed'

let local: Record<string, string> = {}
try { local = Object.fromEntries(readFileSync('.env.local', 'utf8').split('\n').filter(l => l.includes('=') && !l.startsWith('#')).map(l => [l.slice(0, l.indexOf('=')).trim(), l.slice(l.indexOf('=') + 1).trim().replace(/^"|"$/g, '')])) } catch { /* sin .env.local */ }
const env = (k: string) => process.env[k] || local[k] || ''
const URL_ = env('SUPABASE_URL') || env('NEXT_PUBLIC_SUPABASE_URL') || env('VITE_SUPABASE_URL')
const KEY_ = env('SUPABASE_SERVICE_ROLE_KEY') || env('SUPABASE_SECRET_KEY')
if (!URL_ || !KEY_ || URL_.includes('SENSITIVE')) { console.log('[cargar] sin credenciales de Supabase: se omite'); process.exit(0) }
const sb = createClient(URL_, KEY_, { auth: { persistSession: false } })
const ok = (r: { error: { message: string } | null; data?: unknown }, que: string): any => { if (r.error) throw new Error(`${que}: ${r.error.message}`); return r.data } // eslint-disable-line @typescript-eslint/no-explicit-any
const lotes = async (tabla: string, filas: object[], upsert = true) => {
  for (let i = 0; i < filas.length; i += 500) ok(upsert ? await sb.from(tabla).upsert(filas.slice(i, i + 500)) : await sb.from(tabla).insert(filas.slice(i, i + 500)), tabla)
  console.log(`  ${tabla}: ${filas.length}`)
}

async function cuentaSala(email: string, password: string) {
  const { data } = await sb.auth.admin.listUsers()
  const existe = data?.users.find(u => u.email === email)
  if (existe) ok(await sb.auth.admin.updateUserById(existe.id, { password }), 'Actualizar cuenta de sala')
  else ok(await sb.auth.admin.createUser({ email, password, email_confirm: true }), 'Crear cuenta de sala')
  console.log(`  cuenta de sala: ${email}`)
}

async function main() {
  const args = process.argv.slice(2)
  if (args[0] === '--sala') { await cuentaSala(args[1], args[2]); return }
  console.log('Catálogos:')
  await lotes('catalogo_incidentes', catalogo)
  const c = CATALOGOS_INICIALES
  const vacia = async (t: string) => !((await sb.from(t).select('*', { count: 'exact', head: true })).count)
  const marca = async (n: string) => !!(await sb.from('_migraciones').select('nombre').eq('nombre', n).maybeSingle()).data
  const marcar = async (n: string) => ok(await sb.from('_migraciones').upsert({ nombre: n }), 'Marcar ' + n)
  // Modelo de nodos tipo arreglo (1 PTZ + 3 fijas; LPR donde aplica): reemplazo único de la base de cámaras
  const MARCA_CAM = 'seed:camaras-inventario-v1' // Inventario Georeferenciado: 926 cámaras en 238 postes + barrios oficiales
  const nuevaBaseCam = !(await marca(MARCA_CAM))
  if (nuevaBaseCam || await vacia('camaras')) {
    ok(await sb.from('camaras').delete().neq('codigo', ''), 'Vaciar cámaras')
    await lotes('camaras', c.camaras.map(({ codigo, nodo, posicion, sitio, tipo, ambito, lat, lon, azimut, fov, via, alias, barrio, direccion, referencia, propietario, analitica, modelo, megafono }) => ({
      codigo, nodo, posicion, sitio, tipo, ambito, lat, lon, azimut, fov, via: via ?? null, alias: alias ?? [],
      barrio: barrio ?? '', direccion: direccion ?? '', referencia: referencia ?? '', propietario: propietario ?? '', analitica: analitica ?? '', modelo: modelo ?? '', megafono: !!megafono,
    })))
    await marcar(MARCA_CAM)
  }
  if (await vacia('usuarios')) await lotes('usuarios', c.usuarios.map(u => ({ ...u, activo: true })))
  // 11 estaciones operativas (RF-01): se agregan a las existentes una sola vez
  if (await vacia('estaciones') || !(await marca('seed:estaciones-11'))) {
    await lotes('estaciones', c.estaciones.map((nombre, orden) => ({ nombre, orden })))
    await marcar('seed:estaciones-11')
  }
  if (!(await sb.from('listas').select('valor', { count: 'exact', head: true }).eq('tipo', 'script_megafonia')).count)
    await lotes('listas', c.scriptsMegafonia.map((valor, orden) => ({ tipo: 'script_megafonia', valor, orden })))
  if (await vacia('listas')) await lotes('listas', [...c.actitudes.map((valor, orden) => ({ tipo: 'actitud', valor, orden })), ...c.vulnerabilidad.map((valor, orden) => ({ tipo: 'vulnerabilidad', valor, orden }))])

  const { count } = await sb.from('incidencias').select('id', { count: 'exact', head: true })
  // datos de ejemplo regenerados una sola vez con la zona horaria corregida (marca en _migraciones)
  const MARCA = 'seed:sintetica-v2' // data sintética de las 554 categorías sobre las cámaras del inventario + megafonía
  const marcada = await marca(MARCA)
  if (args.includes('--demo') || !count || !marcada) {
    console.log('Data sintética (30 días, 554 categorías):')
    // conservar todo lo registrado por usuarios (sintetico = false); --demo reemplaza también eso
    let reales: Record<string, unknown>[] = []
    if (!args.includes('--demo')) {
      reales = (ok(await sb.from('incidencias').select('*').eq('sintetico', false), 'Leer incidencias reales') ?? []) as Record<string, unknown>[]
      const codigos = new Set(c.camaras.map(x => x.codigo))
      // cámara que ya no existe → PTZ del sitio real más cercano a sus coordenadas
      const ptz = c.camaras.filter(x => x.posicion === 'PTZ')
      const masCercana = (lat: number, lon: number) => ptz.reduce((m, x) => (Math.hypot(x.lat - lat, x.lon - lon) < Math.hypot(m.lat - lat, m.lon - lon) ? x : m))
      reales = reales.map(r => {
        if (codigos.has(String(r.camara))) return { ...r, turno_id: null }
        const n = masCercana(Number(r.lat), Number(r.lon))
        return { ...r, turno_id: null, camara: n.codigo, zona: n.sitio, barrio: n.barrio ?? '', lat: n.lat, lon: n.lon }
      })
      console.log(`  se conservan ${reales.length} incidencias registradas por usuarios`)
    }
    ok(await sb.from('incidencias').delete().neq('id', ''), 'Vaciar incidencias')
    ok(await sb.from('megafonia').delete().eq('sintetico', true), 'Vaciar megafonía sintética')
    ok(await sb.from('turnos').delete().neq('id', ''), 'Vaciar turnos')
    if (reales.length) await lotes('incidencias', reales, false)
    const { incidencias, turnos } = generarBitacora(30)
    await lotes('turnos', turnos.map(t => ({ ...t })))
    await lotes('incidencias', incidencias.map(i => ({
      id: i.id, fecha: i.fecha, hora: i.hora, estacion: i.estacion, evaluador: i.evaluador, camara: i.camara, zona: i.zona, barrio: i.barrio ?? '', lat: i.lat, lon: i.lon,
      azimut: i.azimut, fov: i.fov, n1: i.n1, n2: i.n2, n3: i.n3, id_catalogo: i.idCatalogo, captura: i.captura, tipo_aplicado: i.tipoAplicado,
      alerta: i.alerta, verificada: i.verificada, autolitico: i.autolitico, detalle: i.detalle, observaciones: i.observaciones, descripcion: i.descripcion,
      evidencia_archivo: i.evidenciaArchivo, evidencia_ubicacion: i.evidenciaUbicacion, evidencia_img: i.evidenciaImg, registro: i.registro,
      estado: i.estado, cierre: i.cierre, turno_id: i.turnoId, traza: i.traza, sintetico: true,
    })), false)
    await lotes('megafonia', generarMegafonia(30, turnos).map(m => ({
      id: m.id, tipo_evento: m.tipoEvento, fecha: m.fecha, hora: m.hora, estacion: m.estacion, evaluador: m.evaluador, camara: m.camara,
      lat: m.lat, lon: m.lon, barrio: m.barrio, zona: m.zona, script: m.script, veces: m.veces, satisfactorio: m.satisfactorio,
      llego_unidad: m.llegoUnidad, resuelto_unidad: m.resueltoUnidad, observaciones: m.observaciones, registro: m.registro, turno_id: m.turnoId, sintetico: true,
    })), false)
    await marcar(MARCA)
  } else console.log(`La bitácora ya tiene ${count} incidencias: no se tocó (use --demo para reemplazarla).`)
  // cuenta de acceso de sala desde variables del proyecto (SALA_EMAIL / SALA_PASSWORD)
  if (env('SALA_EMAIL') && env('SALA_PASSWORD')) await cuentaSala(env('SALA_EMAIL'), env('SALA_PASSWORD'))
  // acceso genérico (usuario «invitado») y su perfil en la lista de usuarios
  if (env('GENERICO_EMAIL') && env('GENERICO_PASSWORD')) await cuentaSala(env('GENERICO_EMAIL'), env('GENERICO_PASSWORD'))
  ok(await sb.from('usuarios').upsert({ nombre: 'Usuario genérico', rol: 'Administrador', activo: true }), 'Perfil genérico')
  console.log('Listo.')
}
main().catch(e => { console.error('ERROR', e.message); process.exit(1) })
