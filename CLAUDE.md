# Laboratorio CSC Ibarra (Zabbix)

Laboratorio local de demo del Centro de Seguridad Ciudadana de Ibarra: 145 cámaras ficticias sobre Zabbix 8.0, red GPON e
IP/MPLS simulada, video de muestra con analítica y registro de fallas en una copia local de la bitácora. Solo corre en esta Mac.
Repo GitHub privado `santiagorivera-osctsg/laboratorio-csc-ibarra` (rama `main`). Detalle de uso en `README.md` y `csc-sim/README.md`.

## Arquitectura

| Pieza | Dónde | Puerto |
|---|---|---|
| Zabbix (web, servidores HA a/b, 3 proxies, TimescaleDB) | imágenes oficiales 8.0 | 127.0.0.1:8080 (web), :10051/:10052 |
| Simulador, agente SNMP, aprovisionamiento, ping/traceroute | `csc-sim/` (servicio `csc-sim`) | interno |
| Registro de fallas (alarmas graves → bitácora) | `csc-sim/fallas.py` (servicio `fallas`, volumen `fallas-datos`) | interno 8099 |
| Bitácora local, menú «Fallas técnicas» | `bitacora/` (servicio `bitacora`) | 127.0.0.1:8091 |
| Video RTSP/HLS y 5 cámaras ffmpeg | `lab/mediamtx.yml`, servicios `mediamtx`, `cam-*` | 127.0.0.1:8554, :8888 |
| Mosaico de las 5 cámaras con recuadros | `lab/mosaico/` (servicio `mosaico`) | 127.0.0.1:8090 |
| Analítica (personas, bicicletas, vehículos) | `csc-sim/analitica.py` (servicio `analitica`) | interno 8098 |
| Mesa de ayuda GLPI 11 + MariaDB (perfil `mesa`) | servicios `glpi`, `glpi-db`; `lab/glpi.sh`, `csc-sim/glpi_zbx.py` | 127.0.0.1:8092 |
| Inventario de GLPI desde Zabbix (perfil `mesa`) | `csc-sim/glpi_cmdb.py` (servicio `glpi-cmdb`, cada 60 s) | interno |

Etapas: 1 plataforma HA, 2 SNMP emulado + video RTSP, 3 alarmas a la bitácora, 4 analítica de video, 5 todos los módulos
de Zabbix con datos (APM con ClickHouse, correo, usuarios, acciones, descubrimiento, web, mantenimientos, reportes PDF).

## Reglas que no se negocian

- **Las etapas 1 y 2 llegaron como zips** de otra conversación del usuario y no traían los cambios hechos aquí. Si llega otro
  zip: extraerlo aparte, compararlo y fusionarlo a tres bandas (`git merge-file`). **Nunca `unzip -o` encima.**
- **Secretos fuera de git:** `.env` (contraseña de Admin de Zabbix) y `respaldos/` (copias de la base y de `.env`).
  Los videos y el modelo tampoco se suben: se bajan con `lab/descargar-analitica.sh`, que verifica la huella SHA-256.
- **`bitacora/` es una copia aislada** de `~/bitacora-cesc-ibarra` (desde el commit `7519087`): sin remoto, sin Supabase
  (`Dockerfile.lab` borra los `.env` y compila con `build:web`). Nunca conectarla al repo ni a la base en línea.
  Su historial git quedó en `respaldos/bitacora-laboratorio.git`.
- **Las fallas técnicas no van a la Matriz de incidencias:** el catálogo oficial (554 categorías) no tiene categorías técnicas.
  Solo se registra la causa raíz (`skipDependent`), agrupada por nodo y por gabinete FDT; se cierran solas cuando Zabbix
  confirma la recuperación, nunca a mano. CSC-KPI no se registra.
- **Analítica sin datos personales:** no reconoce rostros, no lee placas ni guarda imágenes. Los videos son de Intel
  (CC BY 4.0) y no son de Ibarra: mantener el crédito visible en el mosaico y en el README.
- **Sincronía de los recuadros:** MediaMTX usa `useAbsoluteTimestamp` (hora enviada por la cámara), la analítica decodifica
  con un hilo (`CAP_PROP_N_THREADS=1`) y el mosaico reproduce ~3 s detrás del vivo. Cambiar cualquiera de los tres desalinea
  los recuadros: medirlo comparando cuadros por RTSP y por HLS antes de dar por bueno un cambio.
- **No editar `escenarios.json` sin restaurarlo:** es la configuración de fallas del usuario. Para una prueba, copiarlo antes
  y dejarlo idéntico al terminar.
- **Plantillas de Zabbix:** se crean desde el código (`plantillas.py`, `plantillas_lab.py`) y `provision.py` las enlaza al
  arrancar `csc-sim`. Una plantilla SNMP necesita la interfaz SNMP antes de enlazarse; Zabbix 8 no tiene
  `hostinterface.create` (usar `host.massadd`).
- Respaldo de archivos y base (`pg_dump`) en `respaldos/<fecha>-antes-…` antes de cada etapa o cambio grande.

- **Etapa 5:** ClickHouse debe ser 26.8.17.4 o posterior (lo exige la telemetría de Zabbix 8.0). Reportes programados: en la API
  `status` 0 es activo; solo un rol tipo Administrador puede gestionarlos. El dashboard estratégico se actualiza en su lugar
  porque los reportes lo referencian. Los usuarios ficticios usan `ZBX_LAB_CLAVE_USUARIOS` de `.env`: no mostrarla.

- **Demo y marca:** `lab/demo.sh` (guion), `lab/reporte-pdf.sh` (PDF con marca OSC y QR firmado, Chromium del servicio
  `zabbix-web-service`), `lab/modo.sh` (liviano/completo), `historia_lab.py` (7 días de analítica y APM). Marca de la web de
  Zabbix en `lab/marca/` (archivo montado: si se edita con `sed -i`, reiniciar `zabbix-web`). La demo de anillo baja el SLA
  simulado; la de fibra no (la FDT es del cliente). La analítica histórica no pasa de 7 días por la compresión de TimescaleDB.

- **GLPI (mesa de ayuda):** `lab/glpi.sh` lo configura todo y se puede repetir. Perfil de compose `mesa` (`COMPOSE_PROFILES=mesa` en
  `.env`): sin él no arranca. Integración oficial de Zabbix (tipo de medio «GLPI», API clásica con app token + user token del
  usuario `zabbix`, perfil Technician por defecto) y acción «CSC · Alarmas graves: tickets en GLPI» (alta o crítica, sin CSC-KPI ni
  lo suprimido). Tokens y claves en `.env` (`GLPI_*`); GLPI cifra el user token con su llave, por eso se escribe con PHP dentro
  del contenedor. GLPI va por HTTP interno: `{$HTTP.TLS.VERIFY:"GLPI"}` = none. Imagen fijada en 11.0.14 (la integración está
  documentada para GLPI 11; hay GLPI 12). La zona horaria necesita un permiso que da root de MariaDB con la clave que dejó en su log.
  No está en `docker-compose.nube.yml`.
  Inventario (`glpi-cmdb`, usuario `cmdb` con perfil Admin y `GLPI_CMDB_TOKEN`): Zabbix es la fuente; el activo se llama
  como el host técnico y no se borra si el host desaparece. Tickets vinculados por la línea «Código: {HOST.HOST}» del
  mensaje (los antiguos, por «Equipo:» o «Host:»). Marca OSC: paleta `lab/glpi/osc.scss` montada en `_themes` y logos de
  `lab/marca/img` en `/pics/osc/`; tras editarla, `bin/console cache:clear`. El magenta nunca va de fondo de texto (contraste).
  Una causa raíz, un ticket: dependencias «flujo RTSP / sin grabación ⟵ cámara sin conexión ⟵ puerto PoE» (`provision.py`),
  operación en el paso 2 y, en `glpi-cmdb`, duplicados del mismo nodo unidos al ticket abierto o resuelto hace < 3 min.
  Un corte de FDT reúne en su ticket las LOS que reporta la OLT (llegadas hasta 10 min antes). Los tickets de equipos de
  terceros (etiqueta `responsable=tercero`) van a la categoría «Eventos de terceros (fuera del SLA) > <causa>».
  Historia sintética: `lab/glpi-historia.sh` (`glpi_historia.py` + `glpi_catalogo.py`). Inicio = ventana del CAD − 27 d − 2 h
  (la fecha efectiva del SLA está en UTC y no sirve). Maestros por la API; el perfil Technician, la base de conocimiento y
  los tickets van por SQL porque el perfil Admin de la API no puede dar ese perfil ni publicar artículos. GLPI guarda
  las fechas en UTC. Tickets sintéticos con `externalid` «HIST-…»; los reales no se tocan.
  Gestión económica: `finanzas.py` es la fuente única (lógica PresuPlan: ECUADOR, USD, CeCo OPERACIONES, sin IVA, caja
  CAPEX 70/20/10). `provision.py` la escribe en el inventario de Zabbix (el ONT de cada cámara pasó a `hardware`) y
  `glpi-cmdb` copia serie, activo fijo (`otherserial`), fabricante y modelo. `glpi_finanzas.py` carga información
  financiera, contratos, costos, presupuestos, proyecto y costos de tickets; corre dentro de `lab/glpi-historia.sh`.
  `lab/respaldo.sh` guarda la base de GLPI y `config/` (con `glpicrypt.key`: sin ella los tokens no se descifran).

- **SLA sin terceros:** OLT, FDT y gestor de OLT (red del cliente) y energía pública (baterías críticas en RECT-* y UPS-CSC-01)
  no cuentan: `inventario.tercero_de` les pone `{$SLA.SERVICIO}` = `TERCERO_*`, que no coincide con ningún servicio del SLA.
  Árbol y SLA informativos «Afectaciones de terceros». Las alarmas de terceros viejas se excluyen como periodos «Tercero · …»;
  `build_slas` conserva las exclusiones ya creadas porque `periodo_inicio()` se mueve con los días. `reporte.py` las separa.

- **Nube:** `docker-compose.nube.yml` + `lab/nube/` (Caddy HTTPS, acceso básico en bitácora/mosaico/correo, `/v/` público), `lab/respaldo.sh` y `lab/restaurar.sh`, guía en `docs/despliegue-nube.md`. `POSTGRES_CLAVE` solo vale al crear la base. Con `ZBX_PASSWORD` distinta de la de fábrica, el simulador cambia la clave inicial de Admin.

## Pruebas

```bash
docker run --rm -v "$PWD/csc-sim:/app" -w /app zabbix-csc-sim python -m unittest discover -s tests
docker run --rm -v "$PWD/csc-sim:/app" zabbix-analitica python -m unittest tests/test_analitica.py
```

Pruebas de punta a punta: `lab/camara-real.sh off|on CAM-U101` (falla en la bitácora en ~1 min, se cierra al encender),
`lab/corte-anillo.sh`, `lab/prueba-ha.sh`. La instalación desde cero (clonar y arrancar con base vacía) no se ha probado.

## Pendientes

- Clave de Postgres escrita en `docker-compose.yml` y Admin de Zabbix con la contraseña de `.env`. Todos los puertos escuchan
  solo en 127.0.0.1 y nginx rechaza otros nombres de host (DNS rebinding). En MediaMTX solo los contenedores publican.
- El autor de las notas de la bitácora lo envía el navegador, sin autenticación.
- Zabbix muestra a la vez «Cámara sin conexión» y «Puerto de cámara caído» cuando cae un puerto (la bitácora ya las une).
- Los videos llegan a 3 personas y la alerta de aglomeración salta con 5: para la demo, macro `{$PERSONAS.MAX}` = 1 en CAM-U101.
- GLPI: una falla de nodo abre un solo ticket. La acción lo abre en el paso 2 (1 min) y Zabbix no ejecuta el paso de un trigger
  cuya dependencia está en problema; si el flujo RTSP se recupera tarde y abre otro, `glpi-cmdb` lo une como duplicado.
- La analítica usa ~2 núcleos con `ANALITICA_INTERVALO_S` = 1,0 (antes 0,5 s y ~3,2 núcleos). Más de 1,6 s hace parpadear los
  recuadros (`DESFASE_MAX_S` = 0,8 en el mosaico). Con 1 s, los recuadros de autos rápidos (CAM-U078) son menos precisos.
