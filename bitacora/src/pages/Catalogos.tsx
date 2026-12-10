import { useState } from 'react'
import { Plus, Trash2, RotateCcw } from 'lucide-react'
import { useStore } from '../lib/store'
import type { Camara, Catalogos as Cat, Rol } from '../lib/types'
import { PageHeader } from '../components/ui'
import CamaraMapa from '../components/CamaraMapa'
import { ubicar } from '../lib/geo'

type Tab = 'camaras' | 'estaciones' | 'usuarios' | 'actitudes' | 'vulnerabilidad' | 'scripts'
const TABS: [Tab, string][] = [['camaras', 'Cámaras (coordenadas y ángulo)'], ['estaciones', 'Estaciones'], ['usuarios', 'Evaluadores y usuarios'], ['actitudes', 'Actitudes (Código Plata)'], ['vulnerabilidad', 'Vulnerabilidad (Código Azul)'], ['scripts', 'Scripts de megafonía']]
const TIPOS_CAM = ['Domo PTZ', 'Fija', 'Lectura de placas'] // no hay cámaras térmicas
const ROLES: Rol[] = ['Evaluador de operaciones', 'Supervisor', 'Administrador']

function ListaSimple({ items, onChange, placeholder }: { items: string[]; onChange: (x: string[]) => void; placeholder: string }) {
  const [nuevo, setNuevo] = useState('')
  const add = () => { const v = nuevo.trim(); if (v && !items.includes(v)) { onChange([...items, v]); setNuevo('') } }
  return (
    <div>
      <div className="mb-4 flex gap-2">
        <input className="input" value={nuevo} onChange={e => setNuevo(e.target.value)} placeholder={placeholder} onKeyDown={e => e.key === 'Enter' && add()} />
        <button type="button" className="btn-primary" onClick={add}><Plus className="h-4 w-4" /> Agregar</button>
      </div>
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {items.map(i => (
          <li key={i} className="flex items-center justify-between px-4 py-2 text-sm">{i}
            <button type="button" className="btn-ghost text-slate-400 hover:text-primary" onClick={() => onChange(items.filter(x => x !== i))} aria-label={`Eliminar ${i}`}><Trash2 className="h-4 w-4" /></button>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function Catalogos() {
  const { catalogos, setCatalogos, restablecer } = useStore()
  const [tab, setTab] = useState<Tab>('camaras')
  const [q, setQ] = useState('')
  const [sel, setSel] = useState<string | null>(null)
  const up = (p: Partial<Cat>) => setCatalogos({ ...catalogos, ...p })
  /** Mover el poste completo; barrio y zona se recalculan con la delimitación barrial */
  const moverNodo = (nodo: string, lat: number, lon: number) => {
    const g = ubicar(lat, lon, catalogos.camaras.filter(x => x.nodo !== nodo))
    up({ camaras: catalogos.camaras.map(x => x.nodo === nodo ? { ...x, lat, lon, ...(g.barrio ? { barrio: g.barrio, sitio: g.zona } : {}) } : x) })
  }
  const upCam = (codigo: string, p: Partial<Camara>) => up({ camaras: catalogos.camaras.map(c => c.codigo === codigo ? { ...c, ...p } : c) })
  const [usr, setUsr] = useState<{ nombre: string; rol: Rol }>({ nombre: '', rol: 'Evaluador de operaciones' })
  const cams = catalogos.camaras.filter(c => !q.trim() || `${c.codigo} ${c.nodo} ${c.barrio ?? ''} ${c.sitio} ${c.tipo} ${c.direccion ?? ''}`.toLowerCase().includes(q.trim().toLowerCase()))
  const camSel = catalogos.camaras.find(c => c.codigo === sel)

  return (
    <div>
      <PageHeader kicker="Administración" titulo="Catálogos de la sala">
        <button type="button" className="btn-secondary" onClick={() => { if (confirm('¿Restablecer la bitácora con los datos de ejemplo? Se perderán los registros locales.')) restablecer() }}><RotateCcw className="h-4 w-4" /> Restablecer datos de ejemplo</button>
      </PageHeader>
      <p className="mb-4 text-sm text-slate-600">El catálogo de incidentes (554 clasificaciones, captura y alerta) se carga desde la MATRIZ oficial y es de solo lectura; consúltelo en <b>Catálogo de incidentes</b>. Aquí se administran los datos operativos.</p>
      <div className="mb-5 flex flex-wrap gap-2 border-b border-slate-200">
        {TABS.map(([k, l]) => <button key={k} type="button" onClick={() => setTab(k)} className={`-mb-px border-b-2 px-4 py-2 text-sm font-semibold ${tab === k ? 'border-primary text-primary' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>{l}</button>)}
      </div>

      {tab === 'camaras' && (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
          <section className="card p-0">
            <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-5 py-3">
              <input className="input max-w-xs" placeholder="Buscar cámara, nodo o zona…" value={q} onChange={e => setQ(e.target.value)} />
              <span className="text-xs text-slate-500">{cams.length} de {catalogos.camaras.length} cámaras · {new Set(catalogos.camaras.map(c => c.nodo)).size} nodos (1 PTZ + 3 fijas). Ángulo de la fija 1 alineado con la calle; ajústelo según la instalación.</span>
            </div>
            <div className="max-h-[65vh] overflow-auto">
              <table className="w-full min-w-[820px] text-sm">
                <thead className="sticky top-0 bg-slate-50"><tr><th className="th">Código</th><th className="th">Nodo</th><th className="th">Pos.</th><th className="th">Barrio · zona</th><th className="th">Tipo</th><th className="th">Latitud</th><th className="th">Longitud</th><th className="th">Azimut °</th><th className="th">FOV °</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {cams.map(c => (
                    <tr key={c.codigo} className={sel === c.codigo ? 'bg-primary-soft' : ''} onClick={() => setSel(c.codigo)}>
                      <td className="td font-semibold">{c.codigo}</td><td className="td text-xs">{c.nodo}</td><td className="td text-xs font-bold">{c.posicion}</td><td className="td text-xs">{c.barrio ? <>{c.barrio}<span className="block text-slate-500">{c.sitio}</span></> : c.sitio}</td>
                      <td className="td"><select className="input w-40 py-1" aria-label={`Tipo ${c.codigo}`} value={c.tipo} onChange={e => upCam(c.codigo, { tipo: e.target.value, fov: e.target.value === 'Domo PTZ' ? 360 : c.fov === 360 ? 90 : c.fov })}>{TIPOS_CAM.map(t => <option key={t}>{t}</option>)}</select></td>
                      <td className="td"><input type="number" step="any" className="input w-32 py-1" aria-label={`Latitud ${c.codigo}`} value={c.lat} onChange={e => moverNodo(c.nodo, Number(e.target.value), c.lon)} /></td>
                      <td className="td"><input type="number" step="any" className="input w-32 py-1" aria-label={`Longitud ${c.codigo}`} value={c.lon} onChange={e => moverNodo(c.nodo, c.lat, Number(e.target.value))} /></td>
                      <td className="td"><input type="number" min={0} max={359} className="input w-20 py-1" aria-label={`Azimut ${c.codigo}`} value={c.azimut} onChange={e => upCam(c.codigo, { azimut: ((Number(e.target.value) % 360) + 360) % 360 })} /></td>
                      <td className="td"><input type="number" min={10} max={360} className="input w-20 py-1" aria-label={`FOV ${c.codigo}`} value={c.fov} onChange={e => upCam(c.codigo, { fov: Number(e.target.value) })} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <section className="card space-y-2 xl:sticky xl:top-20 xl:self-start">
            <div className="section-title">Vista previa del ángulo</div>
            <CamaraMapa camaras={camSel ? catalogos.camaras.filter(c => c.nodo === camSel.nodo) : catalogos.camaras} seleccion={sel} onSelect={setSel} alto={380} />
            <p className="text-xs text-slate-500">Seleccione una fila para ver los sectores del nodo; los cambios de azimut y apertura se reflejan al instante. Latitud/longitud mueven todo el nodo.</p>
          </section>
        </div>
      )}
      {tab !== 'camaras' && (
        <section className="card">
          {tab === 'estaciones' && <ListaSimple items={catalogos.estaciones} onChange={estaciones => up({ estaciones })} placeholder="Nueva estación de videoevaluación" />}
          {tab === 'actitudes' && <ListaSimple items={catalogos.actitudes} onChange={actitudes => up({ actitudes })} placeholder="Nueva actitud observada" />}
          {tab === 'vulnerabilidad' && <ListaSimple items={catalogos.vulnerabilidad} onChange={vulnerabilidad => up({ vulnerabilidad })} placeholder="Nuevo estado de vulnerabilidad" />}
          {tab === 'scripts' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-500">Plantillas del «Script automático» del Registro de Megafonía. Use {'{barrio}'}, {'{zona}'} y {'{hora}'} para que se completen con la ubicación de la cámara.</p>
              <ListaSimple items={catalogos.scriptsMegafonia} onChange={scriptsMegafonia => up({ scriptsMegafonia })} placeholder="Nuevo guion de megafonía" />
            </div>
          )}
          {tab === 'usuarios' && (
            <div>
              <div className="mb-4 grid gap-2 sm:grid-cols-[2fr_1fr_auto]">
                <input className="input" placeholder="Nombre completo" value={usr.nombre} onChange={e => setUsr({ ...usr, nombre: e.target.value })} />
                <select className="input" value={usr.rol} onChange={e => setUsr({ ...usr, rol: e.target.value as Rol })}>{ROLES.map(r => <option key={r}>{r}</option>)}</select>
                <button type="button" className="btn-primary" disabled={!usr.nombre.trim() || catalogos.usuarios.some(u => u.nombre === usr.nombre.trim())}
                  onClick={() => { up({ usuarios: [...catalogos.usuarios, { ...usr, nombre: usr.nombre.trim() }] }); setUsr({ nombre: '', rol: 'Evaluador de operaciones' }) }}><Plus className="h-4 w-4" /> Agregar</button>
              </div>
              <table className="w-full text-sm">
                <thead className="bg-slate-50"><tr><th className="th">Nombre</th><th className="th">Rol</th><th className="th" /></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {catalogos.usuarios.map(u => (
                    <tr key={u.nombre}><td className="td font-semibold">{u.nombre}</td>
                      <td className="td"><select className="input w-56" aria-label={`Rol de ${u.nombre}`} value={u.rol} onChange={e => up({ usuarios: catalogos.usuarios.map(x => x.nombre === u.nombre ? { ...x, rol: e.target.value as Rol } : x) })}>{ROLES.map(r => <option key={r}>{r}</option>)}</select></td>
                      <td className="td text-right"><button type="button" className="btn-ghost text-slate-400 hover:text-primary" aria-label={`Eliminar ${u.nombre}`} onClick={() => up({ usuarios: catalogos.usuarios.filter(x => x.nombre !== u.nombre) })}><Trash2 className="h-4 w-4" /></button></td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
