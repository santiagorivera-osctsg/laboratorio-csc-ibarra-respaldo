import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { CheckCircle2, AlertTriangle, XCircle, ImagePlus, Trash2, RotateCcw, Search } from 'lucide-react'
import { useStore } from '../lib/store'
import type { Detalle, TipoAplicado } from '../lib/types'
import {
  SERVICIOS, buscarCategoria, condicionEspecial, descripcionAutomatica, estadoFormulario, opcionesNivel2, opcionesNivel3,
  resumenDetalle, tipoDetalle, tiposPermitidos, CATALOGO, type BorradorIncidencia,
} from '../lib/matriz'
import { comprimirImagen, fmtCoord, horaActual, hoyISO } from '../lib/utils'
import { AlertaTag, Campo, PageHeader } from '../components/ui'
import UbicacionCamara, { useBarrioZona, type PuntoCamara } from '../components/UbicacionCamara'
import PestanasRegistro from '../components/PestanasRegistro'
import EvidenciaFrame from '../components/EvidenciaFrame'

const num = (v: string) => (v === '' ? null : Math.max(0, Math.floor(Number(v))))

export default function RegistrarIncidencia() {
  const { catalogos, incidencias, guardarIncidencia, sesion, turnoActivo } = useStore()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const evaluadores = catalogos.usuarios.filter(u => u.rol === 'Evaluador de operaciones').map(u => u.nombre)
  const camInicial = catalogos.camaras.find(c => c.codigo === params.get('cam'))

  const [n1, setN1] = useState('')
  const [n2, setN2] = useState('')
  const [n3, setN3] = useState('')
  const [buscar, setBuscar] = useState('')
  const [tipoAplicado, setTipo] = useState<TipoAplicado | ''>('')
  const [fecha, setFecha] = useState(hoyISO())
  const [hora, setHora] = useState(horaActual())
  const [estacion, setEstacion] = useState(catalogos.estaciones[0] ?? '')
  const [evaluador, setEvaluador] = useState(evaluadores.includes(sesion?.usuario ?? '') ? sesion!.usuario : '')
  const [punto, setPunto] = useState<PuntoCamara>(camInicial
    ? { camara: camInicial.codigo, lat: String(camInicial.lat), lon: String(camInicial.lon), azimut: String(camInicial.azimut) }
    : { camara: '', lat: '', lon: '', azimut: '' })
  const { camara, lat, lon, azimut } = punto
  const [verificada, setVerificada] = useState(false)
  const [autolitico, setAutolitico] = useState(false)
  const [detalle, setDetalle] = useState<Detalle>({})
  const [observaciones, setObs] = useState('')
  const [evidenciaImg, setImg] = useState<string | null>(null)
  const [evidenciaArchivo, setArchivo] = useState('')
  const [evidenciaUbicacion, setUbicacion] = useState('')
  const [guardado, setGuardado] = useState('')

  const cat = buscarCategoria(n1, n2, n3)
  const permitidos = cat ? tiposPermitidos(cat.captura) : []
  const td = tipoDetalle(n1, n2)
  const cam = catalogos.camaras.find(c => c.codigo === camara)
  const geo = useBarrioZona(punto, catalogos.camaras)

  const borrador: BorradorIncidencia = {
    fecha, hora, estacion, evaluador, camara, lat: lat === '' ? NaN : Number(lat), lon: lon === '' ? NaN : Number(lon),
    azimut: azimut === '' ? NaN : Number(azimut), n1, n2, n3, verificada, autolitico, detalle, observaciones,
    evidenciaArchivo, evidenciaUbicacion, tipoAplicado,
  }
  const est = estadoFormulario(borrador, incidencias)
  const desc = descripcionAutomatica(borrador)
  const r24 = resumenDetalle(n1, n2, detalle, observaciones)
  const puedeGuardar = est.nivel === 'listo' || est.nivel === 'aviso'
  const condicion = condicionEspecial(cat)

  // Al cambiar un nivel se limpian los inferiores (en Excel había que hacerlo a mano)
  const elegirN1 = (v: string) => { setN1(v); setN2(''); setN3(''); setTipo(''); setDetalle({}) }
  const elegirN2 = (v: string) => {
    setN2(v); setTipo(''); setDetalle({})
    const n3s = opcionesNivel3(n1, v)
    setN3(n3s.length === 1 ? n3s[0] : '')
    if (n3s.length === 1) { const c = buscarCategoria(n1, v, n3s[0]); if (c?.captura === 'T1') setTipo('T1') }
  }
  const elegirN3 = (v: string) => { setN3(v); const c = buscarCategoria(n1, n2, v); setTipo(c?.captura === 'T1' ? 'T1' : '') }
  const resultadosBusqueda = buscar.trim().length >= 3
    ? CATALOGO.filter(c => `${c.id} ${c.n2} ${c.n3}`.toLowerCase().includes(buscar.trim().toLowerCase())).slice(0, 8) : []

  const limpiar = () => {
    setN1(''); setN2(''); setN3(''); setTipo(''); setHora(horaActual()); setVerificada(false); setAutolitico(false)
    setDetalle({}); setObs(''); setImg(null); setArchivo(''); setUbicacion(''); setBuscar('')
  }

  const guardar = (seguir: boolean) => {
    if (!cat || !puedeGuardar) return
    const nueva = guardarIncidencia({
      fecha, hora, estacion, evaluador, camara, zona: geo.zona, barrio: geo.barrio, lat: Number(lat), lon: Number(lon), azimut: Number(azimut), fov: cam?.fov ?? 90,
      n1: cat.n1, n2: cat.n2, n3: cat.n3, idCatalogo: cat.id, captura: cat.captura, tipoAplicado: tipoAplicado as TipoAplicado, alerta: cat.alerta,
      verificada, autolitico, detalle, observaciones: observaciones.trim(), descripcion: desc,
      evidenciaArchivo: evidenciaArchivo.trim(), evidenciaUbicacion: evidenciaUbicacion.trim(), evidenciaImg,
    })
    if (seguir) { setGuardado('Guardado: ' + nueva.id + (cat.alerta === 'Sin alerta en catálogo' ? ' · Alerta pendiente en catálogo' : '')); limpiar(); window.scrollTo({ top: 0, behavior: 'smooth' }) }
    else nav('/bitacora')
  }

  const EstIcon = est.nivel === 'listo' ? CheckCircle2 : est.nivel === 'error' ? XCircle : AlertTriangle
  const estCls = est.nivel === 'listo' ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : est.nivel === 'aviso' ? 'border-amber-300 bg-amber-50 text-amber-900' : est.nivel === 'error' ? 'border-primary/30 bg-primary-soft text-primary-deep' : 'border-slate-300 bg-slate-50 text-slate-700'

  return (
    <div className="mx-auto max-w-[1500px]">
      <PestanasRegistro />
      <PageHeader kicker="Registro de incidencias · Videoevaluación" titulo="Registrar incidencia">
        <button type="button" className="btn-secondary" onClick={() => { if (confirm('Se vaciarán los campos del formulario. Si no ha guardado la incidencia, perderá esa captura. ¿Continuar?')) limpiar() }}><RotateCcw className="h-4 w-4" /> Nuevo registro</button>
      </PageHeader>
      {!turnoActivo && <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">No hay turno abierto: la incidencia se registrará sin asociarse a una entrega de turno.</div>}
      {guardado && <div className="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-800" role="status">{guardado}</div>}

      <div className={`sticky top-[57px] z-[500] mb-5 flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3 text-sm shadow-sm ${estCls}`} role="status">
        <EstIcon className="h-5 w-5 shrink-0" />
        <b>{est.texto}</b>
        {est.motivos.length > 0 && <span className="text-xs">· {est.motivos.join(' · ')}</span>}
        <div className="ml-auto flex gap-2">
          <button type="button" className="btn-secondary" disabled={!puedeGuardar} onClick={() => guardar(true)}>Guardar y nuevo</button>
          <button type="button" className="btn-primary" disabled={!puedeGuardar} onClick={() => guardar(false)}>Guardar en matriz</button>
        </div>
      </div>

      {/* ── Datos del incidente: franja superior (igual que «Datos de la alerta» en Megafonía) ── */}
      <section className="card mb-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div className="section-title">Datos del incidente</div>
          <div className={`inline-flex items-center gap-2 rounded-md px-2.5 py-1 text-xs font-bold ${verificada ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'}`}>
            Incidencia verificada
            <span className="flex gap-1">
              {(['Sí', 'No'] as const).map(v => <button key={v} type="button" aria-pressed={(v === 'Sí') === verificada} onClick={() => setVerificada(v === 'Sí')} className={`rounded px-3 py-0.5 ${(v === 'Sí') === verificada ? 'bg-surface-dark text-white' : 'bg-white text-slate-600 ring-1 ring-slate-300'}`}>{v}</button>)}
            </span>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Campo label="Fecha del incidente"><input type="date" className="input" value={fecha} onChange={e => setFecha(e.target.value)} /></Campo>
          <Campo label="Hora del incidente"><input type="time" step={1} className="input" value={hora} onChange={e => setHora(e.target.value.length === 5 ? e.target.value + ':00' : e.target.value)} /></Campo>
          <Campo label="Estación"><select className="input" value={estacion} onChange={e => setEstacion(e.target.value)}><option value="">Seleccione…</option>{catalogos.estaciones.map(o => <option key={o}>{o}</option>)}</select></Campo>
          <Campo label="Evaluador de operaciones"><select className="input" value={evaluador} onChange={e => setEvaluador(e.target.value)}><option value="">Seleccione…</option>{evaluadores.map(o => <option key={o}>{o}</option>)}</select></Campo>
        </div>
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        {/* ── Izquierda: punto de observación y evidencia ── */}
        <div className="min-w-0 space-y-5">
          <section className="card space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div className="section-title">Punto de observación (cámara)</div>
              <span className="text-[11px] text-slate-500">Coordenadas del inventario · barrio y zona automáticos</span>
            </div>
            <UbicacionCamara camaras={catalogos.camaras} valor={punto} onChange={setPunto} alto={360} />
          </section>

          <section className="card">
            <div className="section-title mb-3">Evidencia (opcional)</div>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <EvidenciaFrame src={evidenciaImg} camara={camara || 'CAM-—'} zona={[geo.barrio, geo.zona].filter(Boolean).join(' · ') || cam?.sitio} fecha={fecha} hora={hora} azimut={Number(azimut) || 0} />
                <div className="mt-2 flex gap-2">
                  <label className="btn-secondary flex-1 cursor-pointer">
                    <ImagePlus className="h-4 w-4" /> {evidenciaImg ? 'Cambiar fotograma' : 'Adjuntar fotograma'}
                    <input type="file" accept="image/*" className="sr-only" onChange={async e => {
                      const f = e.target.files?.[0]; if (!f) return
                      setImg(await comprimirImagen(f)); setArchivo(f.name); if (!evidenciaUbicacion) setUbicacion(`VMS Hexagon Cayuga · Exportaciones/${fecha}`)
                    }} />
                  </label>
                  {evidenciaImg && <button type="button" className="btn-ghost" aria-label="Quitar fotograma" onClick={() => { setImg(null); setArchivo(''); setUbicacion('') }}><Trash2 className="h-4 w-4" /></button>}
                </div>
              </div>
              <div className="space-y-3">
                <Campo label="Nombre / ID del archivo de evidencia"><input className="input" value={evidenciaArchivo} onChange={e => setArchivo(e.target.value)} /></Campo>
                <Campo label="Ubicación de evidencia (texto; no enlace)"><input className="input" value={evidenciaUbicacion} onChange={e => setUbicacion(e.target.value)} /></Campo>
                <p className="text-[11px] text-slate-500">Si registra evidencia, complete el nombre y la ubicación juntos.</p>
              </div>
            </div>
          </section>
        </div>

        {/* ── Derecha: formulario (clasificación + detalle) ── */}
        <div className="min-w-0 space-y-5">
          <section className="card space-y-4">
            <div className="section-title">Clasificación del catálogo</div>
            <div className="relative">
              <span className="label">Búsqueda rápida en el catálogo</span>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input className="input pl-9" placeholder="Ej. choque, libadores, CAT-147…" value={buscar} onChange={e => setBuscar(e.target.value)} />
              </div>
              {resultadosBusqueda.length > 0 && (
                <ul className="absolute z-[600] mt-1 max-h-72 w-full overflow-y-auto rounded-lg border border-slate-200 bg-white shadow-lg">
                  {resultadosBusqueda.map(c => (
                    <li key={c.id}>
                      <button type="button" className="flex w-full items-start gap-2 px-3 py-2 text-left text-sm hover:bg-primary-soft"
                        onClick={() => { setN1(c.n1); setN2(c.n2); setN3(c.n3); setTipo(c.captura === 'T1' ? 'T1' : ''); setDetalle({}); setBuscar('') }}>
                        <span className="font-mono text-xs text-slate-500">{c.id}</span>
                        <span className="flex-1"><b>{c.n3}</b><span className="block text-xs text-slate-500">{c.n1} › {c.n2}</span></span>
                        <AlertaTag a={c.alerta} corto />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <Campo label="Nivel 1 · Servicio">
              <select className="input" value={n1} onChange={e => elegirN1(e.target.value)}><option value="">Seleccione…</option>{SERVICIOS.map(o => <option key={o}>{o}</option>)}</select>
            </Campo>
            <Campo label="Nivel 2 · Categoría">
              <select className="input" value={n2} disabled={!n1} onChange={e => elegirN2(e.target.value)}><option value="">Seleccione…</option>{n1 && opcionesNivel2(n1).map(o => <option key={o}>{o}</option>)}</select>
            </Campo>
            <Campo label="Nivel 3 · Clasificación">
              <select className="input" value={n3} disabled={!n2} onChange={e => elegirN3(e.target.value)}><option value="">Seleccione…</option>{n2 && opcionesNivel3(n1, n2).map(o => <option key={o}>{o}</option>)}</select>
            </Campo>
            {/* resultado del catálogo (ID, alerta y captura) en una sola línea */}
            <div className={`flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border px-3 py-2 text-sm ${cat ? 'border-slate-200 bg-slate-50' : 'border-dashed border-slate-300 text-slate-500'}`}>
              {cat ? <>
                <span className="font-mono text-xs font-semibold text-slate-700">{cat.id}</span>
                <AlertaTag a={cat.alerta} />
                <span className="text-xs text-slate-600">Captura del catálogo: <b>{cat.captura}</b></span>
              </> : <span className="text-xs">Complete los tres niveles para ver el ID, la alerta y la captura del catálogo.</span>}
            </div>
            <div>
              <span className="label">Tipo de captura aplicado</span>
              <div className="flex gap-2">
                {(['T1', 'T2', 'T3'] as TipoAplicado[]).map(t => (
                  <button key={t} type="button" disabled={!permitidos.includes(t)} onClick={() => setTipo(t)} aria-pressed={tipoAplicado === t}
                    className={`flex-1 rounded-lg border py-2 text-sm font-bold disabled:opacity-30 ${tipoAplicado === t ? 'border-primary bg-primary text-white' : 'border-slate-300 text-slate-700 hover:bg-slate-50'}`}>{t}</button>
                ))}
              </div>
            </div>
            {condicion && <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"><b>Condición especial:</b> {condicion}</p>}
            {cat?.id === 'CAT-019' && (
              <label className="flex items-center gap-2 rounded-lg border border-primary/30 bg-primary-soft px-3 py-2 text-sm font-semibold text-primary-deep">
                <input type="checkbox" checked={autolitico} onChange={e => setAutolitico(e.target.checked)} /> Criterio autolítico confirmado (solo CAT-019)
              </label>
            )}
          </section>

          <section className="card space-y-4">
            <div className="section-title">Detalle complementario</div>
            {td && (
              <div className="space-y-3 rounded-lg border border-slate-200 p-3">
                <p className="text-xs text-slate-500">{td === 'plata' ? 'Código Plata: cantidad y actitud.' : 'Código Azul: cantidad, desglose y vulnerabilidad.'}</p>
                <div className="grid grid-cols-2 gap-3">
                  <Campo label="Cantidad total de personas"><input type="number" min={0} className="input" value={detalle.total ?? ''} onChange={e => setDetalle({ ...detalle, total: num(e.target.value) })} /></Campo>
                  {td === 'plata' ? (
                    <Campo label="Actitud observada"><select className="input" value={detalle.actitud ?? ''} onChange={e => setDetalle({ ...detalle, actitud: e.target.value })}><option value="">—</option>{catalogos.actitudes.map(a => <option key={a}>{a}</option>)}</select></Campo>
                  ) : (
                    <>
                      <Campo label="Mujeres"><input type="number" min={0} className="input" value={detalle.mujeres ?? ''} onChange={e => setDetalle({ ...detalle, mujeres: num(e.target.value) })} /></Campo>
                      <Campo label="Hombres"><input type="number" min={0} className="input" value={detalle.hombres ?? ''} onChange={e => setDetalle({ ...detalle, hombres: num(e.target.value) })} /></Campo>
                      <Campo label="Menores"><input type="number" min={0} className="input" value={detalle.menores ?? ''} onChange={e => setDetalle({ ...detalle, menores: num(e.target.value) })} /></Campo>
                      <Campo label="Adultos mayores"><input type="number" min={0} className="input" value={detalle.adultosMayores ?? ''} onChange={e => setDetalle({ ...detalle, adultosMayores: num(e.target.value) })} /></Campo>
                      <Campo label="Estado de vulnerabilidad"><select className="input" value={detalle.vulnerabilidad ?? ''} onChange={e => setDetalle({ ...detalle, vulnerabilidad: e.target.value })}><option value="">—</option>{catalogos.vulnerabilidad.map(a => <option key={a}>{a}</option>)}</select></Campo>
                    </>
                  )}
                </div>
                {td === 'azul' && <p className="text-[11px] text-slate-500">Los menores y adultos mayores pueden estar incluidos en mujeres / hombres; no sumar todos los desgloses como categorías excluyentes.</p>}
              </div>
            )}
            <Campo label="Hechos observados / actuaciones confirmadas">
              <textarea className="input min-h-[110px] resize-y" value={observaciones} onChange={e => setObs(e.target.value)} placeholder="Registre solo hechos y actuaciones confirmados." />
            </Campo>
            {r24 && <div><span className="label">Resumen para registrar con la descripción</span><p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">{r24}</p></div>}
            {!td && <p className="text-[11px] text-slate-500">Las cantidades de personas solo aplican a SERVICIOS MUNICIPALES › Código Plata / Código Azul.</p>}
          </section>
        </div>
      </div>

      <section className="card mt-5">
        <div className="section-title mb-2">Descripción automática de la incidencia</div>
        {desc ? <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-slate-700">{desc}</pre> : <p className="text-sm text-slate-500">Se genera al completar los tres niveles de clasificación.</p>}
        {cam && <p className="mt-3 text-xs text-slate-500">Coordenadas de la cámara: {fmtCoord(cam.lat)}, {fmtCoord(cam.lon)} · azimut {cam.azimut}°{geo.barrio ? ` · barrio ${geo.barrio}, zona ${geo.zona}` : ''}.</p>}
      </section>
    </div>
  )
}
