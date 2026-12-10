import { Camera } from 'lucide-react'
import type { Incidencia } from '../lib/types'
import { nombreClasif, tiempoCierreMin } from '../lib/matriz'
import { fmtCoord, fmtFecha, fmtMin } from '../lib/utils'
import { AlertaTag, EstadoBadge, TipoTag } from './ui'

/** Columnas de «Incidencias registradas» (Matriz). Se comparten con el acta de entrega de turno para que coincidan. */
export function EncabezadoMatriz({ impresion = false }: { impresion?: boolean }) {
  return (
    <tr>
      <th className="th">ID / fecha</th><th className="th">Clasificación (N1 › N2 › N3)</th><th className="th">Cat.</th><th className="th">Tipo</th>
      <th className="th">Alerta</th><th className="th">Cámara · ángulo</th><th className="th">Estación / evaluador</th><th className="th">Estado</th>
      <th className="th">Cierre</th><th className="th">{impresion ? 'Evid.' : <span className="sr-only">Evidencia</span>}</th>
    </tr>
  )
}

export function CeldasMatriz({ e, impresion = false }: { e: Incidencia; impresion?: boolean }) {
  // en el acta impresa no se trunca el texto, para conservar la clasificación completa
  const trunc = impresion ? '' : 'truncate'
  return (
    <>
      <td className="td whitespace-nowrap"><span className="font-mono text-[11px] text-slate-500">{impresion ? e.id : `${e.id.split('-').slice(0, 2).join('-').slice(0, 14)}…`}</span><span className="block font-semibold tabular-nums">{fmtFecha(e.fecha)} {e.hora.slice(0, 5)}</span></td>
      <td className={`td ${impresion ? '' : 'max-w-[340px]'}`}><span className={`block font-semibold ${trunc}`} title={nombreClasif(e)}>{nombreClasif(e)}</span><span className={`block text-xs text-slate-500 ${trunc}`} title={`${e.n1} › ${e.n2}`}>{e.n1.replace('SERVICIO DE ', '').replace('SERVICIOS ', '')} › {e.n2}</span></td>
      <td className="td whitespace-nowrap font-mono text-xs">{e.idCatalogo}</td>
      <td className="td"><TipoTag t={e.tipoAplicado} /></td>
      <td className="td"><AlertaTag a={e.alerta} corto /></td>
      <td className="td whitespace-nowrap"><b>{e.camara}</b> · {e.azimut}°<span className="block text-xs text-slate-500">{e.barrio ? `${e.barrio} · ` : ''}{e.zona} · {fmtCoord(e.lat)}, {fmtCoord(e.lon)}</span></td>
      <td className="td whitespace-nowrap">{e.estacion}<span className={`block text-xs text-slate-500 ${impresion ? '' : 'max-w-[180px] truncate'}`}>{e.evaluador}</span></td>
      <td className="td"><EstadoBadge e={e.estado} /></td>
      <td className="td whitespace-nowrap text-xs tabular-nums">{fmtMin(tiempoCierreMin(e))}</td>
      <td className="td">{e.evidenciaArchivo ? (impresion ? <span className="text-xs">Sí</span> : <Camera className="h-4 w-4 text-slate-400" aria-label="Con evidencia" />) : (impresion ? <span className="text-xs text-slate-400">—</span> : null)}</td>
    </>
  )
}
