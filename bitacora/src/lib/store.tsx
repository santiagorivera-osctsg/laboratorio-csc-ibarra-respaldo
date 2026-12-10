import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { Catalogos, Estado, Incidencia, RegistroMegafonia, Sesion, Turno } from './types'
import { CATALOGOS_INICIALES, generarBitacora, generarMegafonia } from './seed'
import { ahoraISO } from './utils'
import {
  cargarTodo, dbActualizarIncidencia, dbBorrarIncidencia, dbBorrarMegafonia, dbGuardarCatalogos, dbGuardarTurno, dbInsertarIncidencia,
  dbInsertarMegafonia, filaAInc, filaAMeg, filaATurno, modoNube, subirEvidencia, supabase,
} from './db'

/**
 * Almacén de la bitácora (tabla RegistroIncidencias de la MATRIZ).
 * · Modo nube (VITE_SUPABASE_*): lee/escribe en Supabase y recibe cambios en tiempo real de otras pantallas.
 * · Modo local: localStorage del navegador (desarrollo sin conexión).
 */
const KEY = 'csc-ibarra-bitacora-v4' // v4: inventario georreferenciado (926 cámaras) + megafonía
type Datos = { incidencias: Incidencia[]; turnos: Turno[]; megafonia: RegistroMegafonia[]; catalogos: Catalogos }
export type EstadoNube = 'local' | 'sin-acceso' | 'cargando' | 'listo' | 'error'

function semilla(): Datos {
  const { incidencias, turnos } = generarBitacora(30)
  return { incidencias, turnos, megafonia: generarMegafonia(30, turnos), catalogos: CATALOGOS_INICIALES }
}
function loadLocal(): Datos {
  if (modoNube) return { incidencias: [], turnos: [], megafonia: [], catalogos: CATALOGOS_INICIALES }
  try {
    for (const v of ['v1', 'v2', 'v3']) localStorage.removeItem('csc-ibarra-bitacora-' + v)
    const raw = localStorage.getItem(KEY)
    if (raw) {
      const d = JSON.parse(raw) as Datos
      return { ...d, megafonia: d.megafonia ?? [], catalogos: { ...d.catalogos, scriptsMegafonia: d.catalogos.scriptsMegafonia ?? CATALOGOS_INICIALES.scriptsMegafonia } }
    }
  } catch { /* almacenamiento no disponible */ }
  return semilla()
}
function loadSesion(): Sesion | null {
  try { const s = sessionStorage.getItem(KEY + '-sesion'); return s ? JSON.parse(s) : null } catch { return null }
}

interface Ctx extends Datos {
  nube: EstadoNube
  errorNube: string
  sesion: Sesion | null
  turnoActivo: Turno | null
  accesoSala: (email: string, clave: string) => Promise<string | null>
  salirSala: () => Promise<void>
  iniciarSesion: (s: Sesion) => void
  cerrarSesion: () => void
  guardarIncidencia: (i: Omit<Incidencia, 'id' | 'registro' | 'estado' | 'cierre' | 'turnoId' | 'traza'>) => Incidencia
  cambiarEstado: (id: string, estado: Estado) => string | null
  anotar: (id: string, nota: string) => void
  adjuntarEvidencia: (id: string, img: string, archivo: string, ubicacion: string) => void
  borrarIncidencia: (id: string) => void
  guardarMegafonia: (m: Omit<RegistroMegafonia, 'id' | 'registro' | 'turnoId' | 'tipoEvento'>) => RegistroMegafonia
  borrarMegafonia: (id: string) => void
  abrirTurno: (t: Pick<Turno, 'nombre' | 'supervisor' | 'evaluadores'>) => void
  cerrarTurno: (id: string, novedades: string, recibe: string) => void
  setCatalogos: (c: Catalogos) => void
  restablecer: () => void
}

const StoreCtx = createContext<Ctx | null>(null)

export function StoreProvider({ children }: { children: ReactNode }) {
  const [datos, setDatos] = useState<Datos>(loadLocal)
  const [sesion, setSesion] = useState<Sesion | null>(loadSesion)
  const [nube, setNube] = useState<EstadoNube>(modoNube ? 'cargando' : 'local')
  const [errorNube, setErrorNube] = useState('')
  const datosRef = useRef(datos)
  datosRef.current = datos

  // ── Persistencia local ──
  useEffect(() => { if (!modoNube) try { localStorage.setItem(KEY, JSON.stringify(datos)) } catch { /* noop */ } }, [datos])
  useEffect(() => {
    if (modoNube) return
    const h = (e: StorageEvent) => { if (e.key === KEY && e.newValue) setDatos(JSON.parse(e.newValue)) }
    window.addEventListener('storage', h)
    return () => window.removeEventListener('storage', h)
  }, [])

  // ── Nube: sesión de sala, carga inicial y tiempo real ──
  const recargar = useCallback(async () => {
    setNube('cargando')
    try { setDatos(await cargarTodo()); setNube('listo'); setErrorNube('') } catch (e) { setErrorNube((e as Error).message); setNube('error') }
  }, [])
  useEffect(() => {
    if (!supabase) return
    supabase.auth.getSession().then(({ data }) => { if (data.session) recargar(); else setNube('sin-acceso') })
    const { data: sub } = supabase.auth.onAuthStateChange((ev, s) => { if (ev === 'SIGNED_OUT' || !s) setNube('sin-acceso') })
    return () => sub.subscription.unsubscribe()
  }, [recargar])
  useEffect(() => {
    if (!supabase || nube !== 'listo') return
    const sb = supabase
    const canal = sb.channel('bitacora-en-vivo')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'incidencias' }, (p) => {
        setDatos(d => {
          if (p.eventType === 'DELETE') return { ...d, incidencias: d.incidencias.filter(i => i.id !== (p.old as { id: string }).id) }
          const inc = filaAInc(p.new as Record<string, unknown>)
          const resto = d.incidencias.filter(i => i.id !== inc.id)
          return { ...d, incidencias: [inc, ...resto].sort((a, b) => (b.fecha + b.hora).localeCompare(a.fecha + a.hora)) }
        })
      })
      .on('postgres_changes', { event: '*', schema: 'public', table: 'turnos' }, (p) => {
        setDatos(d => {
          if (p.eventType === 'DELETE') return { ...d, turnos: d.turnos.filter(t => t.id !== (p.old as { id: string }).id) }
          const t = filaATurno(p.new as Record<string, unknown>)
          return { ...d, turnos: [t, ...d.turnos.filter(x => x.id !== t.id)].sort((a, b) => b.inicio.localeCompare(a.inicio)) }
        })
      })
      .on('postgres_changes', { event: '*', schema: 'public', table: 'megafonia' }, (p) => {
        setDatos(d => {
          if (p.eventType === 'DELETE') return { ...d, megafonia: d.megafonia.filter(m => m.id !== (p.old as { id: string }).id) }
          const m = filaAMeg(p.new as Record<string, unknown>)
          return { ...d, megafonia: [m, ...d.megafonia.filter(x => x.id !== m.id)].sort((a, b) => (b.fecha + b.hora).localeCompare(a.fecha + a.hora)) }
        })
      })
      .on('postgres_changes', { event: '*', schema: 'public', table: 'camaras' }, () => { cargarTodo().then(setDatos).catch(() => undefined) })
      .subscribe()
    return () => { sb.removeChannel(canal) }
  }, [nube])

  /** Ejecuta la escritura en la nube; si falla, avisa y recarga desde la base para no quedar desincronizado */
  const persistir = (fn: () => Promise<unknown>) => {
    if (!modoNube) return
    fn().catch(e => { setErrorNube((e as Error).message); alert('No se pudo guardar en la base de datos: ' + (e as Error).message); recargar() })
  }

  const accesoSala: Ctx['accesoSala'] = async (email, clave) => {
    if (!supabase) return null
    const { error } = await supabase.auth.signInWithPassword({ email, password: clave })
    if (error) return error.message === 'Invalid login credentials' ? 'Correo o clave incorrectos.' : error.message
    await recargar()
    return null
  }
  const salirSala = async () => { await supabase?.auth.signOut(); cerrarSesion() }

  const turnoActivo = useMemo(() => datos.turnos.find(t => t.estado === 'Abierto') ?? null, [datos.turnos])
  const autor = sesion?.usuario ?? 'Sistema'
  const traza = (e: string) => ({ t: ahoraISO(), e, por: autor })

  const iniciarSesion = useCallback((s: Sesion) => {
    setSesion(s)
    try { sessionStorage.setItem(KEY + '-sesion', JSON.stringify(s)) } catch { /* noop */ }
  }, [])
  const cerrarSesion = useCallback(() => {
    setSesion(null)
    try { sessionStorage.removeItem(KEY + '-sesion') } catch { /* noop */ }
  }, [])

  const mod = (id: string, f: (i: Incidencia) => Incidencia) => {
    const actual = datosRef.current.incidencias.find(i => i.id === id)
    if (!actual) return
    const nueva = f(actual)
    setDatos(d => ({ ...d, incidencias: d.incidencias.map(i => i.id === id ? nueva : i) }))
    return nueva
  }

  const guardarIncidencia: Ctx['guardarIncidencia'] = (i) => {
    const ts = Date.now()
    const nueva: Incidencia = {
      ...i, id: `INC-${ts}-${datosRef.current.incidencias.length + 1}`, registro: ahoraISO(), estado: 'Abierta', cierre: null,
      turnoId: turnoActivo?.id ?? null,
      traza: [traza(`Incidencia registrada · ${i.idCatalogo} · alerta ${i.alerta} · captura ${i.tipoAplicado}`)],
    }
    setDatos(d => ({ ...d, incidencias: [nueva, ...d.incidencias] }))
    persistir(async () => {
      const fila = { ...nueva }
      if (fila.evidenciaImg?.startsWith('data:')) fila.evidenciaImg = await subirEvidencia(fila.id, fila.evidenciaImg)
      await dbInsertarIncidencia(fila)
    })
    return nueva
  }

  /** Abierta → En gestión → Cerrada. El cierre registra la fecha/hora actual (macro CerrarIncidencia). */
  const cambiarEstado: Ctx['cambiarEstado'] = (id, estado) => {
    const inc = datosRef.current.incidencias.find(i => i.id === id)
    if (!inc) return 'Incidencia no encontrada.'
    if (inc.estado === 'Cerrada' || inc.cierre) return 'Esta incidencia ya tiene cierre. No se modificó.'
    let n: Incidencia | undefined
    if (estado === 'Cerrada') {
      const ahora = ahoraISO()
      if (ahora < `${inc.fecha}T${inc.hora}`) return 'No puede cerrar antes de la fecha y hora del incidente.'
      n = mod(id, x => ({ ...x, estado, cierre: ahora, traza: [...x.traza, traza('Incidencia cerrada')] }))
    } else n = mod(id, x => ({ ...x, estado, traza: [...x.traza, traza(`Estado cambiado a «${estado}»`)] }))
    if (n) persistir(() => dbActualizarIncidencia(id, { estado: n!.estado, cierre: n!.cierre, traza: n!.traza }))
    return null
  }

  const anotar: Ctx['anotar'] = (id, nota) => {
    const n = mod(id, x => ({ ...x, traza: [...x.traza, traza('Nota: ' + nota)] }))
    if (n) persistir(() => dbActualizarIncidencia(id, { traza: n.traza }))
  }
  const adjuntarEvidencia: Ctx['adjuntarEvidencia'] = (id, img, archivo, ubicacion) => {
    const n = mod(id, x => ({ ...x, evidenciaImg: img, evidenciaArchivo: archivo, evidenciaUbicacion: ubicacion, traza: [...x.traza, traza('Evidencia adjuntada: ' + archivo)] }))
    if (n) persistir(async () => {
      const ruta = img.startsWith('data:') ? await subirEvidencia(id, img) : img
      await dbActualizarIncidencia(id, { evidenciaImg: ruta, evidenciaArchivo: archivo, evidenciaUbicacion: ubicacion, traza: n.traza })
    })
  }
  const borrarIncidencia: Ctx['borrarIncidencia'] = (id) => {
    setDatos(d => ({ ...d, incidencias: d.incidencias.filter(i => i.id !== id) }))
    persistir(() => dbBorrarIncidencia(id))
  }

  const guardarMegafonia: Ctx['guardarMegafonia'] = (m) => {
    const nuevo: RegistroMegafonia = {
      ...m, id: `MEG-${Date.now()}-${datosRef.current.megafonia.length + 1}`, tipoEvento: 'Alerta de Prevención',
      registro: ahoraISO(), turnoId: turnoActivo?.id ?? null,
    }
    setDatos(d => ({ ...d, megafonia: [nuevo, ...d.megafonia] }))
    persistir(() => dbInsertarMegafonia(nuevo))
    return nuevo
  }
  const borrarMegafonia: Ctx['borrarMegafonia'] = (id) => {
    setDatos(d => ({ ...d, megafonia: d.megafonia.filter(m => m.id !== id) }))
    persistir(() => dbBorrarMegafonia(id))
  }

  const abrirTurno: Ctx['abrirTurno'] = (t) => {
    const ini = ahoraISO()
    const nuevo: Turno = { id: `T-${ini.slice(0, 10)}-${t.nombre[0]}-${ini.slice(11, 16).replace(':', '')}`, nombre: t.nombre, fecha: ini.slice(0, 10), inicio: ini, fin: null, supervisor: t.supervisor, evaluadores: t.evaluadores, novedades: '', recibe: '', estado: 'Abierto' }
    setDatos(d => ({ ...d, turnos: [nuevo, ...d.turnos] }))
    persistir(() => dbGuardarTurno(nuevo))
  }
  const cerrarTurno: Ctx['cerrarTurno'] = (id, novedades, recibe) => {
    const t = datosRef.current.turnos.find(x => x.id === id)
    if (!t) return
    const cerrado: Turno = { ...t, estado: 'Cerrado', fin: ahoraISO(), novedades, recibe }
    setDatos(d => ({ ...d, turnos: d.turnos.map(x => x.id === id ? cerrado : x) }))
    persistir(() => dbGuardarTurno(cerrado))
  }

  const setCatalogos = (c: Catalogos) => {
    const antes = datosRef.current.catalogos
    setDatos(d => ({ ...d, catalogos: c }))
    persistir(() => dbGuardarCatalogos(c, antes))
  }
  const restablecer = () => {
    if (modoNube) { alert('En modo nube los datos de ejemplo se recargan con el script scripts/cargar-supabase.ts.'); return }
    try { localStorage.removeItem(KEY) } catch { /* noop */ }
    setDatos(semilla())
  }

  const value: Ctx = {
    ...datos, nube, errorNube, sesion, turnoActivo, accesoSala, salirSala, iniciarSesion, cerrarSesion, guardarIncidencia,
    cambiarEstado, anotar, adjuntarEvidencia, borrarIncidencia, guardarMegafonia, borrarMegafonia, abrirTurno, cerrarTurno, setCatalogos, restablecer,
  }
  return <StoreCtx.Provider value={value}>{children}</StoreCtx.Provider>
}

export function useStore() {
  const c = useContext(StoreCtx)
  if (!c) throw new Error('useStore fuera de StoreProvider')
  return c
}
