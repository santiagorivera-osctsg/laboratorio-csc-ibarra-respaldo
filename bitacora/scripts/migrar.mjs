/**
 * Aplica las migraciones de supabase/migrations que falten (se ejecuta en el build de Vercel,
 * donde la integración Supabase deja POSTGRES_URL_NON_POOLING). Idempotente: registra lo aplicado
 * en public._migraciones. Sin credenciales (build local) no hace nada.
 */
import { readdirSync, readFileSync } from 'node:fs'
import pg from 'pg'

const url = process.env.POSTGRES_URL_NON_POOLING || process.env.POSTGRES_URL
if (!url || url.includes('SENSITIVE')) { console.log('[migrar] sin credenciales de Postgres: se omite'); process.exit(0) }

const limpia = url.replace(/[?&]sslmode=[^&]*/g, '').replace(/[?&]supa=[^&]*/g, '')
const cli = new pg.Client({ connectionString: limpia, ssl: { rejectUnauthorized: false } })
await cli.connect()
await cli.query('create table if not exists public._migraciones (nombre text primary key, aplicada timestamptz not null default now())')
await cli.query('alter table public._migraciones enable row level security')
const hechas = new Set((await cli.query('select nombre from public._migraciones')).rows.map(r => r.nombre))
const archivos = readdirSync('supabase/migrations').filter(f => f.endsWith('.sql')).sort()
for (const f of archivos) {
  if (hechas.has(f)) continue
  console.log('[migrar] aplicando', f)
  await cli.query('begin')
  try {
    await cli.query(readFileSync(`supabase/migrations/${f}`, 'utf8'))
    await cli.query('insert into public._migraciones (nombre) values ($1)', [f])
    await cli.query('commit')
  } catch (e) { await cli.query('rollback'); console.error('[migrar] ERROR en', f, e.message); process.exit(1) }
}
console.log(`[migrar] al día (${archivos.length} migraciones)`)
await cli.end()
