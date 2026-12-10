import { useCallback, useEffect, useState } from 'react'
import type { Estado, Traza } from './types'

/** Falla técnica creada por el laboratorio a partir de las alarmas de Zabbix (servicio «fallas», csc-sim/fallas.py) */
export interface Falla {
  id: string // FT-nnnnn
  equipo: string
  nombre: string
  zona: string
  titulo: string
  severidad: number // 4 alta · 5 crítica
  inicio: string
  estado: Estado
  cierre: string | null
  alarmas: { eventid: string; nombre: string; inicio: string; fin: string | null }[]
  traza: Traza[]
}
export type Conexion = 'cargando' | 'en-vivo' | 'sin-zabbix' | 'error'
export interface EstadoFallas {
  fallas: Falla[]
  conexion: Conexion
  gestionar: (id: string, por: string) => Promise<string | null>
  anotar: (id: string, por: string, nota: string) => Promise<string | null>
}

const CONSULTA_MS = 5000

export function useFallas(): EstadoFallas {
  const [fallas, setFallas] = useState<Falla[]>([])
  const [conexion, setConexion] = useState<Conexion>('cargando')

  const consultar = useCallback(async () => {
    try {
      const r = await fetch('/api/fallas', { cache: 'no-store', signal: AbortSignal.timeout(4000) })
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const d = (await r.json()) as { conectado: boolean; fallas: Falla[] }
      setFallas(d.fallas)
      setConexion(d.conectado ? 'en-vivo' : 'sin-zabbix')
    } catch { setConexion('error') } // se muestra en pantalla y se reintenta
  }, [])
  useEffect(() => {
    consultar()
    const i = setInterval(consultar, CONSULTA_MS)
    return () => clearInterval(i)
  }, [consultar])

  /** Devuelve el mensaje de error, o null si se guardó */
  const enviar = async (id: string, accion: 'gestion' | 'nota', datos: Record<string, string>) => {
    try {
      const r = await fetch(`/api/fallas/${id}/${accion}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(datos) })
      const d = await r.json()
      if (!r.ok) return (d.error as string) ?? 'No se pudo guardar.'
      await consultar()
      return null
    } catch { return 'No se pudo guardar: el registro de fallas no responde.' }
  }
  return {
    fallas, conexion,
    gestionar: (id, por) => enviar(id, 'gestion', { por }),
    anotar: (id, por, nota) => enviar(id, 'nota', { por, nota }),
  }
}

export const duracionMin = (f: Falla, ahora = Date.now()) => ((f.cierre ? Date.parse(f.cierre) : ahora) - Date.parse(f.inicio)) / 60000
