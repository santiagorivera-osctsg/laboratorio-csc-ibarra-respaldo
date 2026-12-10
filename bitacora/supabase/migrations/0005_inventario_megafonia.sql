-- Inventario Georeferenciado (926 cámaras): barrio, zona y datos del poste
alter table public.camaras add column if not exists barrio      text not null default '';
alter table public.camaras add column if not exists direccion   text not null default '';
alter table public.camaras add column if not exists referencia  text not null default '';
alter table public.camaras add column if not exists propietario text not null default '';
alter table public.camaras add column if not exists analitica   text not null default '';
alter table public.camaras add column if not exists modelo      text not null default '';
alter table public.camaras add column if not exists megafono    boolean not null default false;

-- Barrio autocompletado de la incidencia (la zona ya existía)
alter table public.incidencias add column if not exists barrio text not null default '';

-- Listas: se agregan los guiones de megafonía (Script automático)
alter table public.listas drop constraint if exists listas_tipo_check;
alter table public.listas add constraint listas_tipo_check check (tipo in ('actitud','vulnerabilidad','script_megafonia'));

-- Registro de Megafonía · tipo de evento «Alerta de Prevención»
create table if not exists public.megafonia (
  id                text primary key,            -- MEG-<epoch>-<n>
  tipo_evento       text not null default 'Alerta de Prevención',
  fecha             date not null,
  hora              time not null,
  estacion          text not null,
  evaluador         text not null,
  camara            text not null,
  lat               double precision not null check (lat between -90 and 90),
  lon               double precision not null check (lon between -180 and 180),
  barrio            text not null default '',
  zona              text not null default '',
  script            text not null,
  veces             integer not null check (veces >= 1),
  satisfactorio     boolean not null,
  llego_unidad      boolean not null,
  resuelto_unidad   boolean not null,
  observaciones     text not null default '',
  registro          timestamp not null,
  turno_id          text references public.turnos(id) on delete set null,
  sintetico         boolean not null default false,
  -- «Observaciones / pasos siguientes» es obligatorio cuando no se resolvió con la unidad
  constraint megafonia_obs_si_no_resuelto check (resuelto_unidad or length(trim(observaciones)) > 0)
);
create index if not exists megafonia_fecha_idx on public.megafonia (fecha desc, hora desc);
create index if not exists megafonia_sintetico_idx on public.megafonia (sintetico);

alter table public.megafonia enable row level security;
drop policy if exists autenticados_todo on public.megafonia;
create policy autenticados_todo on public.megafonia for all to authenticated using (true) with check (true);
do $$ begin
  begin alter publication supabase_realtime add table public.megafonia; exception when duplicate_object then null; end;
end $$;
