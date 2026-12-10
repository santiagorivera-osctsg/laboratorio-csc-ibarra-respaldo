import camarasJson from '../data/camaras-ibarra.json'
import listasJson from '../data/listas.json'
import evidenciasJson from '../data/evidencias.json'
import escenasJson from '../data/escenas-categoria.json'
import type { Camara, Catalogos, Detalle, Incidencia, NombreTurno, RegistroMegafonia, TipoAplicado, Turno } from './types'
import { CATALOGO, categoriaPorId, descripcionAutomatica, tipoDetalle, tiposPermitidos } from './matriz'

export const CAMARAS = camarasJson as Camara[]
export const LISTAS = listasJson as { evaluadores: string[]; actitudes: string[]; vulnerabilidad: string[]; estados: string[] }
export const ESCENAS = escenasJson as { escenas: Record<string, { descripcion: string; archivos: string[] }>; categoria: Record<string, string> }
export const EVIDENCIAS = evidenciasJson as { archivo: string; tag: string; lugar: string; titulo: string; autor: string; licencia: string; fuente: string }[]

/** Puestos de videoevaluación de la sala. Valores de partida: ajustar en Catálogos › Estaciones. */
export const ESTACIONES = Array.from({ length: 11 }, (_, k) => `Estación ${String(k + 1).padStart(2, '0')}`)

/** Plantillas del «Script automático» de megafonía (ejemplo, editables en Catálogos). {barrio}, {zona} y {hora} se reemplazan. */
export const SCRIPTS_MEGAFONIA = [
  'Atención. Este sector del barrio {barrio} está siendo monitoreado por el Centro de Seguridad Ciudadana de Ibarra. Por su seguridad, mantenga el orden.',
  'Atención. Se solicita no consumir bebidas alcohólicas en el espacio público. Esta zona está bajo videovigilancia permanente.',
  'Atención. Está prohibido arrojar basura o escombros en la vía pública. Su conducta está siendo registrada por cámaras municipales.',
  'Atención. Se solicita despejar la vía y no obstaculizar el tránsito vehicular ni peatonal. Gracias por su colaboración.',
  'Atención. Se recomienda a la ciudadanía estar pendiente de sus pertenencias. El Centro de Seguridad Ciudadana vigila este sector.',
]
const SUPERVISORES = ['Supervisor de turno A', 'Supervisor de turno B', 'Supervisor de turno C']

export const CATALOGOS_INICIALES: Catalogos = {
  camaras: CAMARAS,
  estaciones: ESTACIONES,
  usuarios: [
    ...LISTAS.evaluadores.map(nombre => ({ nombre, rol: 'Evaluador de operaciones' as const })),
    ...SUPERVISORES.map(nombre => ({ nombre, rol: 'Supervisor' as const })),
    { nombre: 'Administrador CESC', rol: 'Administrador' as const },
    { nombre: 'Usuario genérico', rol: 'Administrador' as const },
  ],
  actitudes: LISTAS.actitudes,
  vulnerabilidad: LISTAS.vulnerabilidad,
  scriptsMegafonia: SCRIPTS_MEGAFONIA,
}

/** Texto final del guion: reemplaza {barrio}, {zona} y {hora} */
export const textoScript = (plantilla: string, v: { barrio?: string; zona?: string; hora?: string }) =>
  plantilla.replace(/\{barrio\}/g, v.barrio || 'este sector').replace(/\{zona\}/g, v.zona || 'Ibarra').replace(/\{hora\}/g, (v.hora ?? '').slice(0, 5))

// ───────────── Generador de la bitácora de ejemplo (determinístico) ─────────────

function prng(seed: number) {
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
}

type Escenario = {
  id: string; peso: number; tags: string[]; obs: string[]
  cam?: (c: Camara) => boolean
  detalle?: (r: () => number) => Detalle
}

const transito = (c: Camara) => ['primary', 'trunk', 'secondary', 'tertiary'].includes(c.via ?? '')
const urbano = (c: Camara) => c.ambito === 'urbano'
const rural = (c: Camara) => c.ambito === 'rural'

const ESCENARIOS: Escenario[] = [
  { id: 'CAT-147', peso: 5, tags: ['plaza', 'plaza-centro', 'parque'], cam: urbano, obs: ['Persona retira una mochila dejada en una banca y se aleja a pie. Se comunica a la UPC del sector; unidad policial verifica el área.', 'Se observa sustracción de un teléfono celular a transeúnte; el autor se retira hacia la calle lateral. Se informa al ECU 911 y se mantiene seguimiento por cámara.'] },
  { id: 'CAT-160', peso: 3, tags: ['calle-auto', 'avenida'], cam: urbano, obs: ['Dos personas manipulan la puerta de un vehículo estacionado y se retiran al notar presencia ciudadana. Se notifica a patrullaje policial.'] },
  { id: 'CAT-155', peso: 2, tags: ['calle-auto'], obs: ['Se registra apertura forzada de vehículo estacionado; se comunica a Policía Nacional con descripción del vehículo y dirección de huida.'] },
  { id: 'CAT-154', peso: 2, tags: ['calle-auto'], obs: ['Persona retira espejo lateral de vehículo estacionado y se aleja a pie. Se reporta al ECU 911.'] },
  { id: 'CAT-088', peso: 4, tags: ['plaza', 'parque', 'plaza-centro'], cam: urbano, obs: ['Grupo de personas en discusión con alteración del orden en espacio público. Se coordina presencia de agentes municipales.', 'Escándalo en vía pública con música a alto volumen y gritos. Se comunica a la UPC; el grupo se dispersa a la llegada de la unidad.'] },
  { id: 'CAT-109', peso: 4, tags: ['parque', 'plaza'], obs: ['Grupo de personas consumiendo bebidas alcohólicas en el parque. Se informa a agentes de control municipal.'] },
  { id: 'CAT-010', peso: 2, tags: ['plaza-centro', 'plaza'], cam: urbano, obs: ['Se observa agresión física entre dos personas en la acera. Se solicita unidad policial y se mantiene seguimiento por cámara hasta su arribo.'] },
  { id: 'CAT-062', peso: 2, tags: ['parque', 'plaza-centro'], obs: ['Persona realiza grafitis sobre mobiliario urbano. Se comunica a agentes municipales con la descripción de la persona.'] },
  { id: 'CAT-064', peso: 1, tags: ['avenida'], obs: ['Señal de tránsito derribada en la intersección. Se informa a la Dirección de Tránsito para su reposición.'] },
  { id: 'CAT-115', peso: 2, tags: ['marcha', 'multitud'], cam: urbano, obs: ['Concentración ciudadana con pancartas; ocupación parcial de la calzada. Se coordina con Policía y Tránsito el desvío vehicular.'] },
  { id: 'CAT-116', peso: 2, tags: ['marcha', 'multitud'], cam: urbano, obs: ['Marcha avanza por la vía principal con acompañamiento policial. Se monitorea el recorrido por cámaras contiguas.'] },
  { id: 'CAT-164', peso: 2, tags: ['calle-auto'], obs: ['Alarma de local comercial activada; en cámara no se observa ingreso de personas. Se comunica al propietario y a la UPC.'] },
  { id: 'CAT-167', peso: 2, tags: ['avenida'], cam: transito, obs: ['Motocicleta con escape modificado circula repetidamente por el sector. Se registra placa visible y se comunica a Tránsito.'] },
  { id: 'CAT-322', peso: 5, tags: ['avenida', 'calle-auto', 'via-rural'], cam: transito, obs: ['Choque entre dos vehículos livianos sin personas heridas visibles; obstrucción de un carril. Se comunica a agentes de tránsito.', 'Alcance entre vehículo particular y taxi en la intersección. Conductores fuera de los vehículos sin lesiones aparentes. Se informa a Tránsito.'] },
  { id: 'CAT-315', peso: 2, tags: ['avenida', 'via-rural'], cam: transito, obs: ['Choque con una persona aparentemente lesionada. Se solicita ambulancia y unidad de tránsito a través del ECU 911.'] },
  { id: 'CAT-313', peso: 1, tags: ['avenida'], cam: transito, obs: ['Peatón impactado por motocicleta al cruzar la vía. Se despacha ambulancia vía ECU 911 y se resguarda la escena por cámara.'] },
  { id: 'CAT-346', peso: 2, tags: ['via-rural', 'avenida'], obs: ['Material pétreo sobre la calzada genera riesgo para la circulación. Se comunica a Obras Públicas y Tránsito.'] },
  { id: 'CAT-350', peso: 2, tags: ['avenida'], cam: transito, obs: ['Vehículo circula en sentido contrario por tramo de una sola vía. Placa registrada por cámara LPR; se comunica a Tránsito.'] },
  { id: 'CAT-362', peso: 2, tags: ['via-rural', 'avenida'], cam: c => rural(c) || transito(c), obs: ['Lectura de placas registra vehículo a velocidad superior al rango permitido en el corredor. Se remite a la unidad de control de tránsito.'] },
  { id: 'CAT-375', peso: 1, tags: ['panoramica'], obs: ['Columna de humo en lote baldío; foco pequeño. Se comunica al Cuerpo de Bomberos.'] },
  { id: 'CAT-377', peso: 1, tags: ['panoramica', 'laguna'], cam: rural, obs: ['Foco de incendio en vegetación de ladera. Se notifica al Cuerpo de Bomberos y a Gestión de Riesgos.'] },
  { id: 'CAT-297', peso: 2, tags: ['plaza', 'calle-gente'], obs: ['Adulto mayor sufre caída en la acera y no logra incorporarse. Se solicita atención prehospitalaria vía ECU 911.'] },
  { id: 'CAT-553', peso: 3, tags: ['avenida'], cam: transito, obs: ['Personas realizan actos circenses en el semáforo durante la luz roja.'], detalle: r => ({ total: 1 + Math.floor(r() * 3), actitud: LISTAS.actitudes[Math.floor(r() * 2)] }) },
  { id: 'CAT-554', peso: 3, tags: ['avenida'], cam: transito, obs: ['Personas ofrecen limpieza de parabrisas a vehículos detenidos en la intersección.'], detalle: r => ({ total: 1 + Math.floor(r() * 3), actitud: LISTAS.actitudes[Math.floor(r() * 3)] }) },
  { id: 'CAT-556', peso: 2, tags: ['parque', 'plaza'], cam: urbano, obs: ['Personas en situación de calle pernoctan en el portal de un local.'], detalle: r => { const m = Math.floor(r() * 2), h = 1 + Math.floor(r() * 2); return { total: m + h, mujeres: m, hombres: h, menores: 0, adultosMayores: Math.floor(r() * 2), vulnerabilidad: LISTAS.vulnerabilidad[Math.floor(r() * 5)] } } },
  { id: 'CAT-557', peso: 2, tags: ['parque'], obs: ['Grupo de libadores ocupa el área verde del parque. Se comunica al responsable territorial municipal.'] },
  { id: 'CAT-558', peso: 3, tags: ['calle-auto', 'plaza-centro'], obs: ['Contenedor de basura desbordado con residuos sobre la acera. Se comunica a la Dirección de Aseo.'] },
  { id: 'CAT-550', peso: 1, tags: ['plaza', 'parque'], obs: ['Activación de alarma comunitaria por persona de calle en el sector. Se informa a Acción Social municipal.'] },
  { id: 'CAT-057', peso: 1, tags: ['fauna'], obs: ['Animal de granja suelto cerca de la vía. Se comunica a la unidad de control animal para su recuperación.'] },
  { id: 'CAT-020', peso: 2, tags: ['plaza', 'multitud'], obs: ['Agentes municipales solicitan seguimiento por cámara durante operativo de control de espacio público.'] },
  { id: 'CAT-023', peso: 2, tags: ['avenida'], cam: transito, obs: ['Tránsito solicita verificación de congestión en la intersección; se reporta flujo detenido por semáforo apagado.'] },
  { id: 'CAT-272', peso: 1, tags: ['plaza', 'calle-gente'], obs: ['Persona colapsa en la vía pública; transeúntes brindan auxilio. Se solicita ambulancia vía ECU 911.'] },
]

const TURNOS: { nombre: NombreTurno; ini: number; fin: number }[] = [
  { nombre: 'Nocturno', ini: 22, fin: 30 }, { nombre: 'Diurno', ini: 6, fin: 14 }, { nombre: 'Vespertino', ini: 14, fin: 22 },
]
const p2 = (n: number) => String(n).padStart(2, '0')
const isoLocal = (d: Date) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`

/** Acción típica por servicio (para los hechos observados de la data sintética) */
const ACCION_N1: Record<string, string> = {
  'SERVICIO DE SEGURIDAD CIUDADANA': 'Se comunica a la UPC del sector y al ECU 911; se mantiene seguimiento por cámara.',
  'SERVICIO DE TRANSITO Y MOVILIDAD': 'Se informa a agentes de tránsito para la regulación del flujo vehicular.',
  'SERVICIO DE GESTION DE SINIESTROS': 'Se notifica al Cuerpo de Bomberos con la ubicación y la referencia de la cámara.',
  'GESTION SANITARIA': 'Se solicita atención prehospitalaria a través del ECU 911.',
  'SERVICIO DE GESTION DE RIESGOS': 'Se reporta a la Dirección de Gestión de Riesgos para su evaluación.',
  'SERVICIO MILITAR': 'Se coordina con la unidad militar competente.',
  'SERVICIOS MUNICIPALES': 'Se comunica a la dirección municipal competente para su atención.',
}
const VERBOS = ['Se observa en cámara', 'Durante el monitoreo se detecta', 'Se verifica por video', 'En ronda de cámaras se identifica']

/**
 * Data SINTÉTICA para evaluar la calidad de la información: cubre las 554 categorías del catálogo (7 servicios)
 * y agrega volumen en los casos frecuentes. Cada registro lleva `sintetico: true` y una escena ficticia referencial
 * según su tipo de caso. Incluye variaciones de calidad deliberadas (registro tardío, sin evidencia, en gestión prolongada).
 */
export function generarBitacora(dias = 30): { incidencias: Incidencia[]; turnos: Turno[] } {
  const r = prng(20260915)
  const pick = <T,>(a: T[]) => a[Math.floor(r() * a.length)]
  const totalPeso = ESCENARIOS.reduce((s, e) => s + e.peso, 0)
  const escenario = () => { let x = r() * totalPeso; for (const e of ESCENARIOS) { if ((x -= e.peso) < 0) return e } return ESCENARIOS[0] }
  const ahora = new Date()
  const inicio = new Date(ahora); inicio.setDate(inicio.getDate() - dias); inicio.setHours(0, 0, 0, 0)

  // ── turnos: 3 por día; el que contiene «ahora» queda abierto ──
  const turnos: Turno[] = []
  for (let d = 0; d <= dias + 1; d++) {
    for (const t of TURNOS) {
      const base = new Date(inicio); base.setDate(base.getDate() + d)
      const ini = new Date(base); ini.setHours(t.nombre === 'Nocturno' ? t.ini - 24 : t.ini)
      const fin = new Date(base); fin.setHours(t.nombre === 'Nocturno' ? t.fin - 24 : t.fin)
      if (ini > ahora || fin < inicio) continue
      const abierto = fin > ahora
      const k = d * 3 + TURNOS.indexOf(t)
      turnos.push({
        id: `T-${isoLocal(ini).slice(0, 10)}-${t.nombre[0]}`, nombre: t.nombre, fecha: isoLocal(ini).slice(0, 10), inicio: isoLocal(ini), fin: abierto ? null : isoLocal(fin),
        supervisor: SUPERVISORES[k % SUPERVISORES.length], evaluadores: Array.from({ length: 4 }, (_, j) => LISTAS.evaluadores[(k * 4 + j) % LISTAS.evaluadores.length]),
        novedades: '', recibe: abierto ? '' : SUPERVISORES[(k + 1) % SUPERVISORES.length], estado: abierto ? 'Abierto' : 'Cerrado',
      })
    }
  }
  const turnoDe = (m: Date) => turnos.find(t => new Date(t.inicio) <= m && (!t.fin || new Date(t.fin) > m)) ?? turnos[turnos.length - 1]

  // ── casos: todas las categorías + volumen en las frecuentes ──
  type Caso = { catId: string; obs?: string; cam?: (c: Camara) => boolean; detalle?: (r: () => number) => Detalle }
  const casos: Caso[] = CATALOGO.map(c => ({ catId: c.id }))
  for (let k = 0; k < 450; k++) { const e = escenario(); casos.push({ catId: e.id, obs: pick(e.obs), cam: e.cam, detalle: e.detalle }) }
  // momento: más actividad de día, menos de madrugada
  const momento = () => {
    for (;;) {
      const m = new Date(inicio.getTime() + r() * (ahora.getTime() - inicio.getTime()))
      const h = m.getHours(); const peso = h < 6 ? 0.35 : h < 9 ? 0.8 : h < 20 ? 1 : 0.7
      if (r() < peso) return m
    }
  }
  const zonaTxt = (c: Camara) => (c.barrio ? `${c.barrio} (${c.sitio})` : c.sitio)

  const incidencias: Incidencia[] = []
  casos.forEach((caso, n) => {
    const cat = categoriaPorId(caso.catId)!
    const m = momento()
    const turno = turnoDe(m)
    const candidatas = CAMARAS.filter(c => !caso.cam || caso.cam(c))
    const cam = pick(candidatas.length ? candidatas : CAMARAS)
    const fecha = isoLocal(m).slice(0, 10), hora = isoLocal(m).slice(11, 19)
    const id = `INC-${m.getTime()}-${n + 1}`
    const tipo: TipoAplicado = pick(tiposPermitidos(cat.captura))
    const td = tipoDetalle(cat.n1, cat.n2)
    const detalle: Detalle = caso.detalle ? caso.detalle(r)
      : td === 'plata' ? { total: 1 + Math.floor(r() * 4), actitud: pick(LISTAS.actitudes) }
      : td === 'azul' ? (() => { const mu = Math.floor(r() * 3), ho = 1 + Math.floor(r() * 3); return { total: mu + ho, mujeres: mu, hombres: ho, menores: Math.floor(r() * 2), adultosMayores: Math.floor(r() * 2), vulnerabilidad: pick(LISTAS.vulnerabilidad) } })()
      : {}
    const nombre = cat.n3.startsWith('Sin desglose') ? cat.n2 : cat.n3
    const observaciones = caso.obs ?? `${pick(VERBOS)} un caso de «${nombre.toLowerCase()}» en el sector ${zonaTxt(cam)} (${cam.codigo}, ${cam.posicion}). ${ACCION_N1[cat.n1] ?? ''}`.trim()
    const evaluador = pick(turno.evaluadores)
    const estacion = ESTACIONES[Math.max(0, turno.evaluadores.indexOf(evaluador)) % ESTACIONES.length]
    // variaciones de calidad deliberadas
    const conEvidencia = r() < 0.85
    const tardio = r() < 0.12
    const registro = new Date(m.getTime() + (tardio ? 25 + r() * 90 : 1 + r() * 7) * 60000)
    const escena = ESCENAS.escenas[ESCENAS.categoria[cat.id]] ?? ESCENAS.escenas.parque
    const img = conEvidencia ? escena.archivos[n % escena.archivos.length] : null
    const rojo = cat.alerta === 'Rojo' || cat.alerta === 'Roja'
    const dur = rojo ? 10 + r() * 60 : 15 + r() * 200
    const edad = (ahora.getTime() - m.getTime()) / 60000
    let estado: Incidencia['estado'] = 'Cerrada'; let cierre: string | null = null
    if (edad < dur) estado = edad < 12 ? 'Abierta' : 'En gestión'
    else if (r() < 0.05) estado = 'En gestión' // casos que quedaron sin cierre (para medir calidad)
    if (estado === 'Cerrada') cierre = isoLocal(new Date(m.getTime() + dur * 60000))
    const evidenciaArchivo = img ? `${id}_${cam.codigo}.jpg` : ''
    const evidenciaUbicacion = img ? `VMS Hexagon Cayuga · Exportaciones/${fecha}` : ''
    const borrador = { fecha, hora, estacion, evaluador, camara: cam.codigo, lat: cam.lat, lon: cam.lon, azimut: cam.azimut, n1: cat.n1, n2: cat.n2, n3: cat.n3, verificada: true, autolitico: cat.id === 'CAT-019', detalle, observaciones, evidenciaArchivo, evidenciaUbicacion, tipoAplicado: tipo }
    const reg = isoLocal(registro)
    incidencias.push({
      ...borrador, id, zona: cam.sitio, barrio: cam.barrio ?? '', fov: cam.fov, idCatalogo: cat.id, captura: cat.captura, alerta: cat.alerta,
      descripcion: descripcionAutomatica(borrador), evidenciaImg: img, registro: reg, estado, cierre, turnoId: turno.id, sintetico: true,
      traza: [
        { t: reg, e: `Incidencia registrada · ${cat.id} · alerta ${cat.alerta} · captura ${tipo}`, por: evaluador },
        ...(estado !== 'Abierta' ? [{ t: isoLocal(new Date(registro.getTime() + 3 * 60000)), e: 'Estado cambiado a «En gestión»', por: evaluador }] : []),
        ...(cierre ? [{ t: cierre, e: 'Incidencia cerrada', por: evaluador }] : []),
      ],
    })
  })
  for (const t of turnos) {
    if (t.estado !== 'Cerrado') continue
    const de = incidencias.filter(i => i.turnoId === t.id)
    t.novedades = `${de.length} incidencias registradas (${de.filter(i => i.alerta === 'Rojo' || i.alerta === 'Roja').length} con alerta roja). ${de.filter(i => i.estado !== 'Cerrada').length} quedan en gestión para el turno entrante.`
  }
  incidencias.sort((a, b) => (b.fecha + b.hora).localeCompare(a.fecha + a.hora))
  turnos.sort((a, b) => b.inicio.localeCompare(a.inicio))
  return { incidencias, turnos }
}

/**
 * Registro de Megafonía SINTÉTICO (alertas de prevención) en postes con megáfono: ~4 por día, con la mezcla de
 * resultados esperable (la mayoría se resuelve con el audio; el resto con unidad o con seguimiento).
 */
export function generarMegafonia(dias: number, turnos: Turno[]): RegistroMegafonia[] {
  const r = prng(20261201)
  const pick = <T,>(a: T[]) => a[Math.floor(r() * a.length)]
  const conMegafono = CAMARAS.filter(c => c.megafono)
  if (!conMegafono.length) return []
  const ahora = new Date()
  const inicio = new Date(ahora); inicio.setDate(inicio.getDate() - dias); inicio.setHours(0, 0, 0, 0)
  const pasos = ['Se deja en seguimiento por cámara y se informa al turno entrante.', 'Se coordina nueva visita de la unidad municipal en la próxima ronda.', 'Se notifica a la UPC del sector para patrullaje preventivo.']
  const out: RegistroMegafonia[] = []
  for (let n = 0; n < dias * 4; n++) {
    const m = new Date(inicio.getTime() + r() * (ahora.getTime() - inicio.getTime()))
    if (m.getHours() < 7 && r() < 0.7) continue
    const cam = pick(conMegafono)
    const turno = turnos.find(t => new Date(t.inicio) <= m && (!t.fin || new Date(t.fin) > m))
    const evaluador = turno ? pick(turno.evaluadores) : pick(LISTAS.evaluadores)
    const fecha = isoLocal(m).slice(0, 10), hora = isoLocal(m).slice(11, 19)
    const satisfactorio = r() < 0.62
    const llegoUnidad = satisfactorio ? r() < 0.15 : r() < 0.7
    const resueltoUnidad = satisfactorio || (llegoUnidad && r() < 0.75)
    out.push({
      id: `MEG-${m.getTime()}-${n + 1}`, tipoEvento: 'Alerta de Prevención', fecha, hora,
      estacion: ESTACIONES[Math.floor(r() * ESTACIONES.length)], evaluador, camara: cam.codigo, lat: cam.lat, lon: cam.lon,
      barrio: cam.barrio ?? '', zona: cam.sitio, script: textoScript(pick(SCRIPTS_MEGAFONIA), { barrio: cam.barrio, zona: cam.sitio, hora }),
      veces: 1 + Math.floor(r() * 3), satisfactorio, llegoUnidad, resueltoUnidad,
      observaciones: !resueltoUnidad ? pick(pasos)
        : !llegoUnidad ? pick(['La alerta por audio fue suficiente; no se requirió la unidad en sitio.', 'Las personas se retiran tras el mensaje; se mantiene monitoreo por cámara.'])
        : !satisfactorio ? 'El mensaje no fue acatado; la unidad en sitio resolvió la novedad.' : '', registro: isoLocal(new Date(m.getTime() + (1 + r() * 6) * 60000)),
      turnoId: turno?.id ?? null, sintetico: true,
    })
  }
  return out.sort((a, b) => (b.fecha + b.hora).localeCompare(a.fecha + a.hora))
}
