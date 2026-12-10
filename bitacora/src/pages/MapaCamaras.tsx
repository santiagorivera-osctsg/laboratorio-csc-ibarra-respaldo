import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { PlusCircle } from 'lucide-react'
import { useStore } from '../lib/store'
import { nombreClasif } from '../lib/matriz'
import { fmtCoord, fmtFecha } from '../lib/utils'
import { AlertaTag, EstadoBadge, PageHeader } from '../components/ui'
import CamaraMapa, { LeyendaTipos, SelectorCamarasNodo, agruparNodos } from '../components/CamaraMapa'
import IncidenciaDrawer from '../components/IncidenciaDrawer'

export default function MapaCamaras() {
  const { catalogos, incidencias } = useStore()
  const [zona, setZona] = useState('Todas')
  const [conos, setConos] = useState(true)
  const [sel, setSel] = useState<string | null>(null)
  const [incSel, setIncSel] = useState<string | null>(null)
  const zonas = ['Todas', ...new Set(catalogos.camaras.map(c => c.sitio))]
  const camaras = useMemo(() => catalogos.camaras.filter(c => zona === 'Todas' || c.sitio === zona), [catalogos.camaras, zona])
  const totalNodos = useMemo(() => agruparNodos(catalogos.camaras).size, [catalogos.camaras])
  const nodosVista = useMemo(() => agruparNodos(camaras).size, [camaras])
  const nodoDe = useMemo(() => Object.fromEntries(catalogos.camaras.map(c => [c.codigo, c.nodo])), [catalogos.camaras])
  const { porNodo, porCam } = useMemo(() => {
    const n: Record<string, number> = {}, c: Record<string, number> = {}
    incidencias.forEach(i => { const nd = nodoDe[i.camara] ?? i.camara; n[nd] = (n[nd] ?? 0) + 1; c[i.camara] = (c[i.camara] ?? 0) + 1 })
    return { porNodo: n, porCam: c }
  }, [incidencias, nodoDe])
  const cam = catalogos.camaras.find(c => c.codigo === sel)
  const camsNodo = cam ? catalogos.camaras.filter(c => c.nodo === cam.nodo) : []
  const deNodo = cam ? incidencias.filter(i => camsNodo.some(c => c.codigo === i.camara)) : []
  const inc = incidencias.find(i => i.id === incSel)

  return (
    <div>
      <PageHeader kicker={`Videovigilancia Ibarra · ${totalNodos} nodos · ${catalogos.camaras.length} cámaras`} titulo="Mapa de nodos y cámaras">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={conos} onChange={e => setConos(e.target.checked)} /> Mostrar sectores de visión</label>
      </PageHeader>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_420px]">
        <section className="card space-y-3">
          <label className="block max-w-sm"><span className="label">Zona (parroquia)</span><select className="input" value={zona} onChange={e => setZona(e.target.value)}>{zonas.map(z => <option key={z}>{z}</option>)}</select></label>
          <CamaraMapa camaras={camaras} seleccion={sel} onSelect={setSel} alto="62vh" conos={conos ? 'todos' : 'seleccion'} conteo={porNodo} />
          <div className="flex flex-wrap items-center justify-between gap-2"><LeyendaTipos /><span className="text-xs text-slate-500">{nodosVista} nodos · {camaras.length} cámaras en vista · fuente: Inventario Georeferenciado · barrios: delimitación barrial de Ibarra</span></div>
        </section>
        <aside className="card">
          {!cam ? <p className="text-sm text-slate-500">Seleccione un nodo o un sector en el mapa para ver el arreglo de cámaras, sus ángulos e incidencias.</p> : (
            <div className="space-y-4">
              <div>
                <div className="section-title">{cam.barrio ? `${cam.barrio} · ` : ''}{cam.sitio}</div>
                <h2 className="text-xl font-bold">{cam.nodo}</h2>
                <p className="font-mono text-xs text-slate-500">{fmtCoord(cam.lat)}, {fmtCoord(cam.lon)} · ámbito {cam.ambito}</p>
                {cam.direccion && <p className="text-xs text-slate-600">{cam.direccion}{cam.referencia ? ` · ${cam.referencia}` : ''}</p>}
                {(cam.propietario || cam.modelo) && <p className="text-xs text-slate-500">{[cam.propietario, cam.modelo, cam.analitica && cam.analitica !== 'N/A' ? cam.analitica : '', cam.megafono ? 'con megáfono' : ''].filter(Boolean).join(' · ')}</p>}
              </div>
              <SelectorCamarasNodo camaras={camsNodo} seleccion={cam.codigo} onSelect={setSel} conteo={porCam} />
              <dl className="grid grid-cols-3 gap-2 text-sm">
                <div className="rounded-lg bg-slate-50 p-2"><dt className="label">Cámara</dt><dd className="font-semibold">{cam.codigo}</dd></div>
                <div className="rounded-lg bg-slate-50 p-2"><dt className="label">Azimut</dt><dd className="text-lg font-bold">{cam.azimut}°</dd></div>
                <div className="rounded-lg bg-slate-50 p-2"><dt className="label">Apertura</dt><dd className="text-lg font-bold">{cam.fov}°</dd></div>
              </dl>
              <Link to={`/nuevo?cam=${cam.codigo}`} className="btn-primary w-full"><PlusCircle className="h-4 w-4" /> Registrar incidencia en {cam.codigo}</Link>
              <div>
                <div className="label">Incidencias del nodo ({deNodo.length})</div>
                <ul className="max-h-[36vh] space-y-2 overflow-y-auto">
                  {deNodo.slice(0, 40).map(i => (
                    <li key={i.id}>
                      <button type="button" onClick={() => setIncSel(i.id)} className="flex w-full items-start justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:border-primary/40 hover:bg-primary-soft/40">
                        <span className="min-w-0"><b className="block truncate">{nombreClasif(i)}</b><span className="text-xs text-slate-500">{fmtFecha(i.fecha)} {i.hora.slice(0, 5)} · {i.camara.split('-').pop()} · {i.idCatalogo}</span></span>
                        <span className="flex shrink-0 flex-col items-end gap-1"><AlertaTag a={i.alerta} corto /><EstadoBadge e={i.estado} /></span>
                      </button>
                    </li>
                  ))}
                  {deNodo.length === 0 && <li className="text-sm text-slate-500">Sin incidencias registradas.</li>}
                </ul>
              </div>
            </div>
          )}
        </aside>
      </div>
      {inc && <IncidenciaDrawer inc={inc} onClose={() => setIncSel(null)} />}
    </div>
  )
}
