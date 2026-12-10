-- Otros nombres del mismo poste en el KML de fibra (p. ej. P_CAM_S_155 = IBA-155-DOMO)
alter table public.camaras add column if not exists alias text[] not null default '{}';
