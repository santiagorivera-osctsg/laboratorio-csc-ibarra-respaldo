import type { ReactNode } from 'react'
import type { Estado } from '../lib/types'
import { claseAlerta } from '../lib/matriz'

export function AlertaTag({ a, corto }: { a: string; corto?: boolean }) {
  const txt = a === 'Sin alerta en catálogo' && corto ? 'Sin alerta' : a
  return <span className={`inline-flex items-center whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-bold ${claseAlerta(a)}`}>{txt}</span>
}

export function TipoTag({ t }: { t: string }) {
  return <span className="inline-flex min-w-[2rem] justify-center rounded-md bg-surface-dark px-1.5 py-0.5 text-xs font-bold text-white">{t}</span>
}

const ESTADO_CLS: Record<Estado, string> = {
  Abierta: 'bg-amber-100 text-amber-800',
  'En gestión': 'bg-sky-100 text-sky-800',
  Cerrada: 'bg-slate-100 text-slate-600',
}
export function EstadoBadge({ e }: { e: Estado }) {
  return <span className={`badge whitespace-nowrap ${ESTADO_CLS[e]}`}>{e}</span>
}

export function Kpi({ label, valor, nota, destacado }: { label: string; valor: ReactNode; nota?: string; destacado?: boolean }) {
  return (
    <div className={`card ${destacado ? 'border-primary/30 bg-primary-soft' : ''}`}>
      <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{label}</div>
      <div className="mt-2 text-3xl font-bold tabular-nums text-slate-900">{valor}</div>
      {nota && <div className="mt-1 text-xs text-slate-500">{nota}</div>}
    </div>
  )
}

export function PageHeader({ kicker, titulo, children }: { kicker: string; titulo: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <div className="section-title mb-1">{kicker}</div>
        <h1 className="text-2xl font-bold text-slate-900">{titulo}</h1>
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

export function Barra({ label, n, max, color = '#b3121f' }: { label: string; n: number; max: number; color?: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,12rem)_1fr_2.5rem] items-center gap-3 text-sm">
      <span className="truncate text-slate-600" title={label}>{label}</span>
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full" style={{ width: max ? `${(n / max) * 100}%` : 0, background: color }} />
      </div>
      <span className="text-right font-semibold tabular-nums text-slate-700">{n}</span>
    </div>
  )
}

export function Campo({ label, children, hint, auto }: { label: string; children: ReactNode; hint?: string; auto?: boolean }) {
  return (
    <label className="block">
      <span className="label">{label}{auto && <span className="ml-1 rounded bg-slate-200 px-1 text-[9px] text-slate-600">AUTO</span>}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  )
}
