-- Nodos tipo arreglo: varias cámaras en la misma coordenada (1 PTZ + fijas en ángulo para 360°)
alter table public.camaras add column if not exists nodo text;
alter table public.camaras add column if not exists posicion text;
create index if not exists camaras_nodo_idx on public.camaras (nodo);
