import { useState } from 'react'
import { X, ImagePlus, Trash2, MapPin } from 'lucide-react'
import type { Estado, Incidencia } from '../lib/types'
import { useStore } from '../lib/store'
import { tiempoCierreMin, nombreClasif } from '../lib/matriz'
import { comprimirImagen, fmtCoord, fmtFecha, fmtFechaHora, fmtMin } from '../lib/utils'
import { AlertaTag, EstadoBadge, TipoTag } from './ui'
import EvidenciaFrame from './EvidenciaFrame'
import CamaraMapa from './CamaraMapa'

export default function IncidenciaDrawer({ inc, onClose }: { inc: Incidencia; onClose: () => void }) {
  const { cambiarEstado, anotar, adjuntarEvidencia, borrarIncidencia, catalogos, sesion } = useStore()
  const [nota, setNota] = useState('')
  const [msg, setMsg] = useState('')
  const [tab, setTab] = useState<'detalle' | 'descripcion' | 'mapa'>('detalle')
  const cam = catalogos.camaras.find(c => c.codigo === inc.camara)
  const camSnapshot = { codigo: inc.camara, nodo: cam?.nodo ?? inc.camara, posicion: cam?.posicion ?? '', sitio: inc.zona, tipo: cam?.tipo ?? 'Fija', ambito: cam?.ambito ?? '', lat: inc.lat, lon: inc.lon, azimut: inc.azimut, fov: inc.fov }
  const esAdmin = sesion?.rol !== 'Evaluador de operaciones'

  const estado = (e: Estado) => { const err = cambiarEstado(inc.id, e); setMsg(err ?? (e === 'Cerrada' ? 'Incidencia cerrada con la fecha y hora actual del equipo.' : '')) }
  const subir = async (f?: File) => {
    if (!f) return
    adjuntarEvidencia(inc.id, await comprimirImagen(f), f.name, inc.evidenciaUbicacion || 'Adjunto en bitácora')
  }
  const borrar = () => {
    const v = prompt(`Se eliminará permanentemente el registro.\nPara confirmar, escriba exactamente el ID:\n${inc.id}`)
    if (v === null) return
    if (v.trim() !== inc.id) { setMsg('El ID no coincide. No se eliminó ningún registro.'); return }
    borrarIncidencia(inc.id); onClose()
  }

  const campos: [string, React.ReactNode][] = [
    ['ID catálogo', inc.idCatalogo], ['Servicio (N1)', inc.n1], ['Categoría (N2)', inc.n2], ['Clasificación (N3)', inc.n3],
    ['Captura catálogo', inc.captura], ['Tipo aplicado', <TipoTag t={inc.tipoAplicado} />], ['Alerta', <AlertaTag a={inc.alerta} />],
    ['Fecha / hora', `${fmtFecha(inc.fecha)} ${inc.hora}`], ['Estación', inc.estacion], ['Evaluador', inc.evaluador],
    ['Cámara', `${inc.camara} · ${cam?.nodo ?? ''}${cam ? ' · ' + cam.tipo : ''}`],
    ['Barrio / zona', [inc.barrio, inc.zona].filter(Boolean).join(' · ') || '—'],
    ['Coordenadas', `${fmtCoord(inc.lat)}, ${fmtCoord(inc.lon)}`], ['Ángulo', `Azimut ${inc.azimut}° · FOV ${inc.fov}°`],
    ['Verificada', inc.verificada ? 'Sí' : 'No'], ['Registro', fmtFechaHora(inc.registro)], ['Cierre', fmtFechaHora(inc.cierre)],
    ['Tiempo hasta cierre', fmtMin(tiempoCierreMin(inc))],
    ['Evidencia', inc.evidenciaArchivo ? `${inc.evidenciaArchivo} — ${inc.evidenciaUbicacion}` : 'No registrada'],
  ]

  return (
    <>
      <div className="no-print fixed inset-0 z-[1000] bg-surface-dark/40" onClick={onClose} />
      <div className="fixed inset-y-0 right-0 z-[1001] flex w-full max-w-xl flex-col bg-white shadow-2xl" role="dialog" aria-label={`Detalle ${inc.id}`}>
        <div className="flex items-start justify-between gap-3 bg-surface-dark px-5 py-4 text-white">
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{inc.n1}</div>
            <div className="text-lg font-bold leading-tight">{nombreClasif(inc)}</div>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-300">
              <span className="font-mono text-xs text-red-300">{inc.id}</span>
              <AlertaTag a={inc.alerta} corto /><TipoTag t={inc.tipoAplicado} /><EstadoBadge e={inc.estado} />{inc.sintetico && <span className="badge bg-violet-200 text-violet-900">Dato sintético</span>}
            </div>
          </div>
          <div className="flex shrink-0 gap-1">
            <button type="button" onClick={onClose} className="rounded-lg p-2 hover:bg-white/10" aria-label="Cerrar"><X className="h-5 w-5" /></button>
          </div>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          <div>
            <EvidenciaFrame src={inc.evidenciaImg} camara={inc.camara} zona={inc.zona} fecha={inc.fecha} hora={inc.hora} azimut={inc.azimut} />
            <label className="mt-2 inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-primary hover:underline">
              <ImagePlus className="h-4 w-4" /> {inc.evidenciaImg ? 'Reemplazar fotograma' : 'Adjuntar fotograma'}
              <input type="file" accept="image/*" className="sr-only" onChange={e => subir(e.target.files?.[0])} />
            </label>
          </div>

          <div className="flex gap-1 border-b border-slate-200">
            {([['detalle', 'Datos de la matriz'], ['descripcion', 'Descripción automática'], ['mapa', 'Cámara y ángulo']] as const).map(([k, l]) => (
              <button key={k} type="button" onClick={() => setTab(k)} className={`-mb-px border-b-2 px-3 py-2 text-xs font-semibold ${tab === k ? 'border-primary text-primary' : 'border-transparent text-slate-500'}`}>{l}</button>
            ))}
          </div>

          {tab === 'detalle' && (
            <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-2 text-sm">
              {campos.map(([k, v]) => <div key={k} className="contents"><dt className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{k}</dt><dd className="text-slate-800">{v}</dd></div>)}
              {inc.observaciones && <div className="contents"><dt className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Hechos observados</dt><dd className="text-slate-800">{inc.observaciones}</dd></div>}
            </dl>
          )}
          {tab === 'descripcion' && <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-4 font-sans text-xs leading-relaxed text-slate-700">{inc.descripcion}</pre>}
          {tab === 'mapa' && (
            <div className="space-y-2">
              <CamaraMapa camaras={cam ? catalogos.camaras.filter(c => c.nodo === cam.nodo).map(c => c.codigo === inc.camara ? { ...c, lat: inc.lat, lon: inc.lon, azimut: inc.azimut, fov: inc.fov } : c) : [camSnapshot]} seleccion={inc.camara} alto={280} />
              <p className="flex items-center gap-1 text-xs text-slate-500"><MapPin className="h-3.5 w-3.5" /> {fmtCoord(inc.lat)}, {fmtCoord(inc.lon)} · azimut {inc.azimut}° · campo de visión {inc.fov}°</p>
            </div>
          )}

          <section>
            <div className="label">Seguimiento (Abierta → En gestión → Cerrada)</div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary" disabled={inc.estado !== 'Abierta'} onClick={() => estado('En gestión')}>Pasar a «En gestión»</button>
              <button type="button" className="btn-primary" disabled={inc.estado === 'Cerrada'} onClick={() => estado('Cerrada')}>Cerrar incidencia</button>
              {esAdmin && <button type="button" className="btn-ghost text-slate-500 hover:text-primary" onClick={borrar}><Trash2 className="h-4 w-4" /> Borrar registro</button>}
            </div>
            {msg && <p className="mt-2 text-xs font-semibold text-primary">{msg}</p>}
          </section>

          <section>
            <div className="label">Trazabilidad</div>
            <ol className="relative space-y-3 border-l-2 border-primary/20 pl-4">
              {inc.traza.map((t, i) => (
                <li key={i} className="text-sm">
                  <span className="absolute -left-[5px] mt-1.5 h-2 w-2 rounded-full bg-primary" />
                  <div className="text-xs font-semibold text-primary">{fmtFechaHora(t.t)} · {t.por}</div>
                  <div className="text-slate-700">{t.e}</div>
                </li>
              ))}
            </ol>
            <div className="mt-3 flex gap-2">
              <input className="input" placeholder="Agregar actuación confirmada…" value={nota} onChange={e => setNota(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && nota.trim()) { anotar(inc.id, nota.trim()); setNota('') } }} />
              <button type="button" className="btn-secondary" onClick={() => { if (nota.trim()) { anotar(inc.id, nota.trim()); setNota('') } }}>Añadir</button>
            </div>
          </section>
        </div>
      </div>
    </>
  )
}
