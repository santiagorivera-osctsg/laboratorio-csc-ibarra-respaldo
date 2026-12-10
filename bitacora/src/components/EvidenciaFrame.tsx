import { useEffect, useState } from 'react'
import { ImagePlus } from 'lucide-react'
import { urlEvidencia } from '../lib/db'
import { EVIDENCIAS } from '../lib/seed'

interface Props { src: string | null; camara: string; zona?: string; fecha: string; hora: string; azimut: number; className?: string }

/** Fotograma de evidencia con sello en pantalla (OSD) tipo VMS: cámara, fecha/hora, azimut. De noche se muestra en modo IR. */
export default function EvidenciaFrame({ src: origen, camara, zona, fecha, hora, azimut, className = '' }: Props) {
  const [src, setSrc] = useState<string | null>(origen && !origen.startsWith('storage:') ? origen : null)
  useEffect(() => {
    let vivo = true
    if (!origen) setSrc(null)
    else if (!origen.startsWith('storage:')) setSrc(origen)
    else urlEvidencia(origen).then(u => { if (vivo) setSrc(u) })
    return () => { vivo = false }
  }, [origen])
  if (!src) {
    return <div className={`flex aspect-video flex-col items-center justify-center gap-1 rounded-xl border border-dashed border-slate-300 bg-slate-50 text-sm text-slate-500 ${className}`}><ImagePlus className="h-6 w-6" />Sin fotograma de evidencia</div>
  }
  const h = Number(hora.slice(0, 2))
  const noche = h >= 19 || h < 6
  const credito = EVIDENCIAS.find(e => e.archivo === src)
  return (
    <div className={className}>
    <figure className="relative overflow-hidden rounded-xl bg-black">
      <img src={src} alt={`Fotograma ${camara} ${fecha} ${hora}`} className="aspect-video w-full object-cover"
        style={noche ? { filter: 'grayscale(1) brightness(.78) contrast(1.25)' } : undefined} />
      <div className="pointer-events-none absolute inset-0 font-mono text-[11px] font-bold text-white [text-shadow:0_1px_2px_#000]">
        <span className="absolute left-2 top-2">{camara}{zona ? ` · ${zona.toUpperCase()}` : ''}</span>
        <span className="absolute right-2 top-2">{fecha.split('-').reverse().join('-')} {hora}</span>
        <span className="absolute bottom-2 left-2">AZ {String(azimut).padStart(3, '0')}° {noche && '· IR'}</span>
        <span className="absolute bottom-2 right-2 flex items-center gap-1"><span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />REC</span>
      </div>
    </figure>
    {credito && <p className="mt-1 text-[10px] text-slate-500">Foto ilustrativa de Ibarra: {credito.autor} · {credito.licencia} · Wikimedia Commons</p>}
    {src.startsWith('/escenas/') && <p className="mt-1 text-[10px] text-slate-500">Escena ficticia referencial (data sintética): no es evidencia real.</p>}
    </div>
  )
}
