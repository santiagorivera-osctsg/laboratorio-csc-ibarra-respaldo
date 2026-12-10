# Bitácora de incidencias · Videoevaluación — Centro de Seguridad Ciudadana de Ibarra

App para registrar y tipificar las incidencias de la sala de videovigilancia del CESC Ibarra (GAD Municipal San Miguel de Ibarra).

## Fuentes que mandan
- **Tipificación y base de datos:** `~/Desktop/Ibarra App CEntro Seguridad C/MATRIZ INCIDENCIAS V01.xlsm` (hojas FORMULARIO, MATRIZ, CATALOGO, GUIA, LISTAS) y `Listado_de_incidentes_atado a Tipos de captura_15092026.xlsx`. Reemplazó al esquema VP/FP del artefacto original (2026-11-30, a pedido del usuario: «borrar lo anterior y cambiar por ello»).
- **Cámaras (fuente vigente desde 2026-12-01):** «Inventario Georeferenciado.xlsx» (Drive, hoja Entidades Publicas) → `scripts/importar_inventario.py <xlsx> src/data --previa <camaras KML de git> --reporte dif.csv`: **926 cámaras en 238 postes** (197 PTZ, 705 fijas, 24 LPR; 234 postes con megáfono CH-100W), coordenadas exactas sin redondear, código IBA-nnn-DOMO/FIJAn/LPRn-INT → nodo IBA-nnn, posiciones PTZ/F1-3/L1-3. Propietarios GADI, ECU 911, MINEDEC. Sin azimut en el inventario: se hereda del poste KML más cercano (≤80 m); 41 postes quedan en 0/120/240°. No se copian IP, serial ni firmware (el JSON va en el bundle). Dato a revisar: IBA-269-LPR1 está en otra coordenada que LPR2/LPR3.
- **Barrios y zonas:** `~/Desktop/delimitacion_barrial_Ibarra.json` (148 polígonos DPA 2021, EPSG:32717, solo las 5 parroquias urbanas) → `scripts/importar_barrios.py` → `src/data/barrios-ibarra.json` (WGS84, simplificado 1,5 m). Zona = parroquia (nombres cortos del inventario). `src/lib/geo.ts › ubicar()`: polígono que contiene el punto; fuera de ellos (38 postes rurales + 4 periféricos) barrio/parroquia del poste más cercano del inventario (≤1,5 km). 64 postes tienen barrio distinto entre inventario y polígono: manda el polígono.
- **Cámaras (anterior, ya no se usa):** `~/Desktop/Ibarra App CEntro Seguridad C/ENLACES DE FIBRA NOLIMITS.kml` → `scripts/importar_kml.py`: 327 puntos de cámara (P_CAM_D/S, IBA-nn-DOMO, IBA-UE, CAMARA n) unidos (≤15 m, o mismo nombre ≤60 m) en **216 sitios reales** × (1 PTZ + 3 fijas) = **864 cámaras**. El KML no trae tipo ni ángulo (azimut por calle OSM o ruta de fibra; 14 rurales en 0°). Elegido por el usuario el 2026-11-30.
- **Cámaras (más antigua, ya no se usa):** proyecto FibraPlan «Videovigilancia Ibarra 145 nodos» (sesión 8f3e327e…, **solo lectura**): 145 nodos (105 urbanos, 40 rurales) con coordenadas reales. Cada nodo es un **arreglo**: 1 PTZ + 3 fijas a 120° (360°) → 580 cámaras. Tipos existentes: **PTZ, Fija y LPR** (no hay térmicas). El usuario indica que la base real tiene **más de 940 cámaras** (varias por coordenada): pendiente recibir el archivo e importarlo con `scripts/importar_camaras_base.py`.
- **Diseño visual:** Gestor Documental del GAD (https://gestor-documental-2txlkvb5sq-uc.a.run.app/) — Montserrat, primary #b3121f, deep #7f0c16, accent #e4132a, sidebar #1f2429, fondo #f5f6fa.

## Stack y despliegue
React 18 + Vite 5 + TypeScript + Tailwind 3 + react-router 6 + Leaflet 1.9 (tiles OSM) + supabase-js + lucide-react. Dev: `npm run dev` (puerto 3700, modo local con localStorage porque las variables de Vercel son *sensitive* y no se pueden bajar).

| Pieza | Dónde |
|---|---|
| Repo | GitHub privado `santiagorivera-osctsg/bitacora-cesc-ibarra` (rama `main`) |
| Web | Vercel equipo `osctsg`, proyecto `bitacora-cesc-ibarra` → **https://bitacora-cesc-ibarra.vercel.app**. Cada push a `main` despliega producción. |
| Base | Supabase creado por la integración de Vercel (variables `SUPABASE_*`, `POSTGRES_*`, `NEXT_PUBLIC_SUPABASE_*`, todas *sensitive*). |
| Acceso de sala | Supabase Auth, cuenta `SALA_EMAIL` / `SALA_PASSWORD` (variables de Vercel; copia local en `.env.local`). |

- El build (`npm run build`) corre `scripts/migrar.mjs` (aplica `supabase/migrations` pendientes, registro en `public._migraciones`) y `scripts/cargar-supabase.ts` (catálogo oficial siempre; cámaras/listas/usuarios solo si están vacíos; bitácora demo solo si está vacía o falta la marca; cuenta de sala). Sin credenciales ambos se omiten.
- Migración nueva = archivo `supabase/migrations/000N_*.sql` + push. Nunca editar una migración ya aplicada.
- El build de Vercel corre en UTC: la carga usa `TZ=America/Guayaquil`.
- Commits con autor `Santiago Rivera <santiago.rivera@osctopsolutionsgroup.com>` (config local del repo); con otro autor Vercel bloquea el despliegue.
- Dockerfile (nginx :8080) disponible para Cloud Run, no usado.

## Datos (regenerables)
- `scripts/importar_matriz.py <MATRIZ.xlsm> src/data` → `catalogo-incidencias.json` (554 CAT) y `listas.json` (13 evaluadores, actitudes, vulnerabilidad).
- `scripts/importar_camaras.py <sesión FibraPlan> src/data/camaras-ibarra.json` → 4 cámaras por nodo (`CAM-U001-P`, `-F1..F3`, nodo `NODO-U001`); azimut de F1 estimado con la calle OSM más cercana, F2/F3 a +120°/+240°; F1 es LPR (FOV 35°) en el corredor rural y en 1 de cada 3 nodos de vías principales (supuesto). Editables en Catálogos.
- `scripts/importar_camaras_base.py <base.csv|xlsx> src/data/camaras-ibarra.json` → base real: agrupa por coordenada idéntica (o columna nodo), reparte azimut/FOV de las fijas si faltan. Tras importar, subir la marca `seed:camaras-kml-v1` → `-v2` en `scripts/cargar-supabase.ts` para que el build reemplace las cámaras.
- **Data sintética** (`generarBitacora(30)` en `src/lib/seed.ts`): 30 días, las 554 categorías + ~450 casos frecuentes (~1.000 incidencias), columna `sintetico = true` (filtro «Origen del dato» en la Matriz; se pueden quitar filtrando por esa columna). Variaciones de calidad deliberadas: ~15 % sin evidencia, ~12 % registro tardío, ~5 % sin cierre. Panel «Calidad de la información» en Reportes (`src/components/CalidadDatos.tsx`).
- `public/escenas/*.jpg` + `src/data/escenas-categoria.json`: 47 escenas FICTICIAS dibujadas por `scripts/generar_escenas.py` (×2 variantes, marca «ESCENA REFERENCIAL · SINTÉTICA»), asignadas a cada CAT por reglas de palabras clave.
- `public/evidencias/ibarra-XX.jpg` + `src/data/evidencias.json`: 21 fotos reales de Ibarra de Wikimedia Commons (CC BY-SA / CC BY / CC0), adaptadas a 1280×720; créditos en Catálogo de incidentes. Son ilustrativas, no grabaciones del VMS.

## Estructura
- `src/lib/matriz.ts` réplica de fórmulas: niveles dependientes (LISTAS!B2/C2), ID (J24), tipos permitidos (D2), condición especial (B18), descripción automática (B20), resumen detalle (R24), estado del formulario (B28 + validaciones de GuardarIncidencia), tiempo hasta cierre.
- `src/lib/seed.ts` catálogos operativos + generador determinístico de 7 días de bitácora (3 turnos/día, turno en curso abierto).
- `src/lib/db.ts` acceso a Supabase (lectura paginada, escritura, evidencias en Storage `evidencias` con URL firmada). `src/lib/store.tsx` modo nube (Supabase + realtime de incidencias/turnos/cámaras) o modo local (localStorage `csc-ibarra-bitacora-v4`).
- Páginas: Inicio, Registrar incidencia (FORMULARIO), Matriz de incidencias, Mapa de cámaras, Turnos y entrega, Catálogo de incidentes, Reportes (dashboard de la GUIA), Catálogos.

## Cambios ERC 2026-12-01 (Especificación de Requisitos de Cambio, Drive)
- RF-01: 11 estaciones (`Estación 01–11`, nombres genéricos hasta recibir el listado oficial). En Supabase se agregan una vez (marca `seed:estaciones-11`).
- RF-02/03: `src/components/UbicacionCamara.tsx` (compartido por Registrar incidencia y Megafonía): búsqueda de poste, mapa, lat/lon exactas y Barrio/Zona AUTO con `useBarrioZona`. Incidencias guardan `barrio`.
- RF-04/05: pestaña y ruta `/megafonia` (`src/pages/Megafonia.tsx`, tipo de evento «Alerta de Prevención»), tabla `megafonia` (migración 0005, check: observaciones obligatorias si cualquiera de las preguntas 3, 4 o 5 es «No» (migración 0006)). Solo postes con megáfono. Script automático = plantillas de EJEMPLO (`SCRIPTS_MEGAFONIA`, lista `script_megafonia`, editables en Catálogos) con {barrio}/{zona}/{hora}; pendiente el texto oficial.
- Marcas de carga: `seed:camaras-inventario-v1` (reemplaza cámaras), `seed:sintetica-v2` (regenera sintéticos + ~110 registros de megafonía sintéticos). Las incidencias con `sintetico = false` se conservan siempre (antes dependía de la marca `seed:demo-kml`). localStorage `csc-ibarra-bitacora-v4`.

## Reglas de negocio (de la MATRIZ)
- Nivel 1 → 2 → 3 con coincidencia única en catálogo; al cambiar un nivel se limpian los inferiores.
- Captura T1 → tipo T1; captura T2/T3 → tipo T2 o T3. Alerta del catálogo tal cual («Rojo» y «Roja» se conservan); «Sin alerta en catálogo» permite guardar con aviso.
- Obligatorios: fecha, hora, estación, evaluador, cámara, latitud, longitud, tipo aplicado, verificada = Sí. CAT-019 exige criterio autolítico. Evidencia opcional: nombre y ubicación juntos.
- Duplicado = misma fecha+hora+estación+cámara+ID catálogo.
- Detalle Código Plata (cantidad, actitud) / Código Azul (cantidad, desglose, vulnerabilidad) solo para SERVICIOS MUNICIPALES.
- Estados Abierta → En gestión → Cerrada; cierre con fecha/hora actual, no antes del incidente; tiempo hasta cierre desde el incidente. Borrar registro (supervisor) exige escribir el ID.

## Pendientes / supuestos a confirmar
- «Estación»: 11 estaciones genéricas (Estación 01–11), editable; falta el listado oficial con nomenclatura.
- Texto oficial del «Script automático» de megafonía.
- Supervisores genéricos («Supervisor de turno A/B/C»): reemplazar por nombres reales.
- Azimut y apertura reales de las cámaras (el inventario no los trae).
- Autenticación individual por evaluador (hoy: una cuenta de sala compartida + selección de usuario).
