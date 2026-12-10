-- Bitácora de incidencias · Videoevaluación CESC Ibarra
-- Esquema parametrizado según «MATRIZ INCIDENCIAS V01» (CATALOGO, LISTAS, RegistroIncidencias).

-- ── Catálogo oficial (tabla CatalogoIncidentes, 554 filas) ──
create table if not exists public.catalogo_incidentes (
  id        text primary key,            -- CAT-xxx
  n1        text not null,               -- Nivel 1 · servicio
  n2        text not null,               -- Nivel 2 · categoría
  n3        text not null,               -- Nivel 3 · clasificación
  captura   text not null check (captura in ('T1','T2/T3')),
  alerta    text not null,               -- Rojo | Roja | Naranja | Amarilla | Verde | Azul | Sin alerta en catálogo
  fila      integer
);
create unique index if not exists catalogo_niveles_uq on public.catalogo_incidentes (n1, n2, n3);

-- ── Cámaras del proyecto de videovigilancia (coordenadas y ángulo) ──
create table if not exists public.camaras (
  codigo  text primary key,
  sitio   text not null,
  tipo    text not null,
  ambito  text not null default 'urbano',
  lat     double precision not null check (lat between -90 and 90),
  lon     double precision not null check (lon between -180 and 180),
  azimut  integer not null default 0 check (azimut between 0 and 359),
  fov     integer not null default 90 check (fov between 1 and 360),
  via     text
);

-- ── Listas operativas (LISTAS) ──
create table if not exists public.usuarios (
  nombre text primary key,
  rol    text not null check (rol in ('Evaluador de operaciones','Supervisor','Administrador')),
  activo boolean not null default true
);
create table if not exists public.estaciones (
  nombre text primary key,
  orden  integer not null default 0
);
create table if not exists public.listas (
  tipo  text not null check (tipo in ('actitud','vulnerabilidad')),
  valor text not null,
  orden integer not null default 0,
  primary key (tipo, valor)
);

-- ── Turnos y entrega ──
create table if not exists public.turnos (
  id          text primary key,
  nombre      text not null check (nombre in ('Diurno','Vespertino','Nocturno')),
  fecha       date not null,
  inicio      timestamp not null,
  fin         timestamp,
  supervisor  text not null,
  evaluadores text[] not null default '{}',
  novedades   text not null default '',
  recibe      text not null default '',
  estado      text not null default 'Abierto' check (estado in ('Abierto','Cerrado'))
);
create unique index if not exists un_turno_abierto on public.turnos ((true)) where estado = 'Abierto';

-- ── RegistroIncidencias (MATRIZ) ──
create table if not exists public.incidencias (
  id                  text primary key,          -- INC-<epoch>-<n>
  fecha               date not null,             -- Fecha incidente
  hora                time not null,             -- Hora incidente
  estacion            text not null,
  evaluador           text not null,
  camara              text not null,
  zona                text not null default '',
  lat                 double precision not null check (lat between -90 and 90),
  lon                 double precision not null check (lon between -180 and 180),
  azimut              integer not null default 0,
  fov                 integer not null default 90,
  n1                  text not null,
  n2                  text not null,
  n3                  text not null,
  id_catalogo         text not null references public.catalogo_incidentes(id),
  captura             text not null,             -- fotografía histórica del catálogo
  tipo_aplicado       text not null check (tipo_aplicado in ('T1','T2','T3')),
  alerta              text not null,             -- fotografía histórica del catálogo
  verificada          boolean not null check (verificada),
  autolitico          boolean not null default false,
  detalle             jsonb not null default '{}'::jsonb,
  observaciones       text not null default '',
  descripcion         text not null,
  evidencia_archivo   text not null default '',
  evidencia_ubicacion text not null default '',
  evidencia_img       text,                      -- ruta pública (/evidencias/…) o ruta en Storage (storage:…)
  registro            timestamp not null,
  estado              text not null default 'Abierta' check (estado in ('Abierta','En gestión','Cerrada')),
  cierre              timestamp,
  turno_id            text references public.turnos(id) on delete set null,
  traza               jsonb not null default '[]'::jsonb,
  constraint tipo_permitido check ((captura = 'T1' and tipo_aplicado = 'T1') or (captura = 'T2/T3' and tipo_aplicado in ('T2','T3'))),
  constraint autolitico_cat019 check (id_catalogo <> 'CAT-019' or autolitico),
  constraint evidencia_completa check ((evidencia_archivo = '') = (evidencia_ubicacion = '')),
  constraint cierre_posterior check (cierre is null or cierre >= (fecha + hora))
);
-- regla de duplicado de la MATRIZ
create unique index if not exists incidencia_duplicada_uq on public.incidencias (fecha, hora, estacion, camara, id_catalogo);
create index if not exists incidencias_fecha_idx on public.incidencias (fecha desc, hora desc);
create index if not exists incidencias_estado_idx on public.incidencias (estado);
create index if not exists incidencias_camara_idx on public.incidencias (camara);

-- Columnas calculadas de la MATRIZ (Mes incidente, Tiempo cierre min)
create or replace view public.matriz_incidencias with (security_invoker = true) as
select i.*,
       date_trunc('month', i.fecha)::date as mes_incidente,
       case when i.cierre is null then null
            else round((extract(epoch from (i.cierre - (i.fecha + i.hora))) / 60)::numeric, 1) end as tiempo_cierre_min
from public.incidencias i;

-- ── Seguridad: solo usuarios autenticados (cuenta de sala) ──
do $$ declare t text; begin
  foreach t in array array['catalogo_incidentes','camaras','usuarios','estaciones','listas','turnos','incidencias'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('drop policy if exists autenticados_todo on public.%I', t);
    execute format('create policy autenticados_todo on public.%I for all to authenticated using (true) with check (true)', t);
  end loop;
end $$;
-- el catálogo oficial es de solo lectura desde la app
drop policy if exists autenticados_todo on public.catalogo_incidentes;
create policy catalogo_lectura on public.catalogo_incidentes for select to authenticated using (true);

-- ── Tiempo real para ver cambios en vivo entre pantallas de la sala ──
do $$ begin
  begin alter publication supabase_realtime add table public.incidencias; exception when duplicate_object then null; end;
  begin alter publication supabase_realtime add table public.turnos; exception when duplicate_object then null; end;
  begin alter publication supabase_realtime add table public.camaras; exception when duplicate_object then null; end;
end $$;

-- ── Storage para fotogramas adjuntados ──
insert into storage.buckets (id, name, public) values ('evidencias', 'evidencias', false) on conflict (id) do nothing;
drop policy if exists evidencias_lectura on storage.objects;
drop policy if exists evidencias_subida on storage.objects;
create policy evidencias_lectura on storage.objects for select to authenticated using (bucket_id = 'evidencias');
create policy evidencias_subida on storage.objects for insert to authenticated with check (bucket_id = 'evidencias');
