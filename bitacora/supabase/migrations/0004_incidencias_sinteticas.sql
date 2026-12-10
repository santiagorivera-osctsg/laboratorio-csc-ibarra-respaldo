-- Datos sintéticos para evaluar la calidad de la información (se pueden filtrar y borrar: delete from incidencias where sintetico)
alter table public.incidencias add column if not exists sintetico boolean not null default false;
create index if not exists incidencias_sintetico_idx on public.incidencias (sintetico);
