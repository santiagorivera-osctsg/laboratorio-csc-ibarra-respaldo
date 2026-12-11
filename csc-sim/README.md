# CSC Ibarra · Simulación para Zabbix

Simula en Zabbix 8.0 el **Centro de Seguridad Ciudadana (CSC) de Ibarra** con datos ficticios, a partir del diseño
FibraPlan *«Videovigilancia Ibarra 145 nodos»* (3 OLT Nokia, 10 FDT, 145 cámaras, anillo IP/MPLS 10G).

## Qué crea

| Capa | Hosts | Origen |
|---|---|---|
| Nodos de videovigilancia | 145 nodos = 145 ONT Nokia G-010G-Q + 145 switches PoE + 145 cámaras (PTZ 4K, domo, bala, LPR) | FibraPlan (ubicación, FAT/FDT/OLT, pérdida óptica) |
| Planta externa | 10 gabinetes FDT | FibraPlan |
| Acceso GPON | 3 OLT Nokia Lightspan MF-2 | FibraPlan |
| Transporte | 3 routers Nokia 7250 IXR-e + 3 enlaces 10G (E01, E02, E03) | FibraPlan |
| Interconexión externa | Enlace 100G desde el router de borde del CSC + SIS ECU 911 Ibarra (60 cámaras compartidas, integración CAD) | ficticio |
| Energía | 3 rectificadores −48 V, UPS 40 kVA, generador, sensor ambiental | FibraPlan + ficticio |
| Internet y seguridad | 2 enlaces ISP, 2 firewalls en HA | ficticio |
| Red del CSC | 2 switches núcleo, switch centro de datos, switch sala | ficticio |
| Video | VMS gestión, 3 servidores de grabación, NAS 480 TB, videowall, analítica LPR | ficticio |
| Bases de datos | Incidentes (primaria + réplica), VMS, placas leídas | ficticio |
| Aplicaciones | CAD despacho, portal ciudadano, API gateway, GIS, notificaciones, VMS web | ficticio |
| Indicadores | CSC-KPI (disponibilidad, video total, incidentes) | calculado |

Además:
- **17 plantillas** con items trapper, triggers en español y mapas de valores.
- **Geolocalización** de todos los hosts (inventario), que se ve en el widget Geomap.
- **Mapa de red** «CSC Ibarra · Topología de red». Los enlaces del anillo y el de 100G se ponen rojos cuando caen.
  Cada FDT abre su **submapa de nodos** (ONT → switch PoE → cámara) con un clic.
- **Correlación de alarmas en cadena:** cámara → switch del nodo → ONT → FDT → OLT → router.
- **Servicios y SLA:** 12 servicios de negocio bajo «CSC Ibarra · Servicio integral», SLA global 99.97 % y por servicio 99.9 %.
- **Afectaciones de terceros, fuera del SLA:** las OLT, la fibra troncal (FDT) y el gestor de OLT (`SRV-GESTOR-OLT`) son del
  cliente, y los cortes de energía pública (baterías críticas en los RECT de las centrales o en `UPS-CSC-01`) también se excluyen.
  Sus hosts llevan `{$SLA.SERVICIO}` = `TERCERO_OLT` / `TERCERO_ENERGIA` y las etiquetas `responsable=tercero` y `causa_tercero`.
  Sus eventos no tocan ningún servicio del SLA: van al árbol «Afectaciones de terceros (fuera del SLA)» y al SLA informativo
  del mismo nombre. Router y servidores dependen de «Baterías críticas» para que la causa raíz sea el corte eléctrico.
  Las alarmas de terceros anteriores a la regla quedan como periodos «Tercero · …» excluidos de los SLA. Los enlaces del
  anillo IP/MPLS y los routers siguen contando.
- **Dashboards:** «CSC Ibarra · Centro de operaciones», «CSC Ibarra · Cámaras» y «CSC Ibarra · SLA e histórico».

## Laboratorio · Etapa 1 (plataforma)

| Componente | Detalle |
|---|---|
| Base de datos | PostgreSQL 16 + **TimescaleDB**, con compresión de datos de más de 7 días |
| Servidor | **Clúster HA**: `zabbix-server-a` (activo) y `zabbix-server-b` (en espera) |
| Proxies | `proxy-csc`, `proxy-sai`, `proxy-car`, cada uno en la red de su central; guardan hasta 24 h de datos sin servidor |
| Simulador | Envía los datos de cada central a su proxy y los del núcleo al nodo activo del clúster |

Pruebas (desde `~/zabbix`):

```bash
lab/estado.sh                 # clúster HA, proxies, compresión TimescaleDB, simulador
lab/prueba-ha.sh              # detiene el nodo activo y mide cuánto tarda el otro en tomar el control
lab/corte-anillo.sh SAI 10    # aísla San Antonio 10 min (E01+E02 caídos); al volver no hay huecos en los datos
lab/corte-anillo.sh CAR 5     # lo mismo con Caranqui (E02+E03)
```

## Laboratorio · Etapa 2 (realismo)

**SNMP emulado.** El simulador incluye un agente SNMP v2c (comunidad `public`) que responde con el estado en vivo:

| Equipo | Puerto UDP | Qué publica |
|---|---|---|
| RTR-CSC-01 / RTR-SAI-01 / RTR-CAR-01 | 16101 / 16102 / 16103 | sistema, interfaces te1–te4 (+ te5/te6 núcleo y hu1 100G al ECU 911 en el CSC) |
| OLT-001 / OLT-002 / OLT-003 | 16111 / 16112 / 16113 | sistema, uplinks, puertos PON y **tabla de ONT** (serie, cámara, PON, estado, Rx/Tx, causa, distancia) |
| SW-CORE-01 / SW-CORE-02 | 16121 / 16122 | sistema e interfaces |

Zabbix descubre solo las interfaces (IF-MIB) y las **ONT de cada OLT** (LLD), y diagnostica la causa de cada caída:
**LOS** (corte de fibra), **dying gasp** (nodo sin energía) o **LOF** (señal degradada). Nuevo escenario: `falla_energia_nodo` con objetivo `SWN-U046`.

**Video RTSP real.** MediaMTX con 5 cámaras que transmiten video de muestra (CAM-U046, U101, U071, U078, U058):

```bash
lab/camara-real.sh                  # estado de los 5 flujos
lab/camara-real.sh off CAM-U046     # apaga la cámara: alarma REAL en ~1 min
lab/camara-real.sh on CAM-U046
```

Verlas: VLC → `rtsp://localhost:8554/CAM-U046`, o en el navegador `http://localhost:8888/CAM-U046/`.

**Mosaico:** las 5 cámaras en una sola página en `http://localhost:8090` (solo desde esta Mac). Código en `lab/mosaico/`.

## Laboratorio · Etapa 3 (alarmas a la bitácora)

Las alarmas graves de Zabbix (severidad alta o crítica) abren una **falla técnica** en una copia local de la Bitácora CSC Ibarra
y la cierran solas cuando Zabbix confirma la recuperación.

| Pieza | Detalle |
|---|---|
| `fallas` | `csc-sim/fallas.py`: consulta la API de Zabbix cada 5 s. Guarda en el volumen `fallas-datos` y, si se reinicia, retoma las alarmas abiertas |
| `bitacora` | Copia local de la bitácora en `~/zabbix/bitacora` (rama `laboratorio`, sin remoto ni Supabase): `http://localhost:8091` → menú **Fallas técnicas** |

- Solo registra la **causa raíz**: un corte de gabinete es una sola falla, con las alarmas de sus cámaras en el seguimiento.
  Las alarmas de un mismo nodo (cámara, switch PoE, ONT) van juntas. El indicador CSC-KPI no se registra.
- Una alarma que aparece cuando su causa raíz ya se resolvió espera 60 s: casi siempre es el equipo terminando de recuperarse.
- Desde la bitácora el operador toma la falla en gestión y agrega notas. No se cierra a mano: la cierra Zabbix.
- Las fallas van en una sección propia y no en la Matriz de incidencias: el catálogo oficial no tiene categorías para fallas técnicas.
- Si el servicio estuvo detenido, no registra las alarmas que se abrieron y cerraron mientras tanto.

Prueba: `lab/camara-real.sh off CAM-U101` → en ~1 min aparece la falla → `lab/camara-real.sh on CAM-U101` → se cierra en ~1 min.

## Laboratorio · Etapa 4 (analítica de video)

Cuatro cámaras (CAM-U046, U101, U071, U078) transmiten video de muestra en bucle y el servicio `analitica` cuenta **personas,
bicicletas y vehículos**. CAM-U058 conserva la imagen de prueba. Todo se procesa en el equipo, en CPU: no identifica
personas, no lee placas ni guarda imágenes.

```bash
lab/descargar-analitica.sh      # una sola vez: 4 videos y el modelo, 51 MB (no están en git)
docker compose up -d --build
```

| Dónde | Qué se ve |
|---|---|
| Mosaico `http://localhost:8090` | Recuadros y conteos. El video va ~3 s detrás para que cada recuadro caiga sobre su imagen |
| Zabbix → «CSC Ibarra · Analítica de video» | Máximo simultáneo de cada clase, cada 30 s |

Alertas: **posible aglomeración** (dos envíos seguidos con `{$PERSONAS.MAX}` personas o más; por defecto 5) y **analítica
detenida** (3 min sin datos). Los videos de muestra llegan a 3 personas: para la demo, crea en el host CAM-U101 la macro
`{$PERSONAS.MAX}` = 1. Se borra al reiniciar `csc-sim`. Son de severidad media o menor, así que no pasan a la bitácora.

Usa unos 2 núcleos con un análisis por segundo y cámara. Se ajusta con `ANALITICA_INTERVALO_S` en `docker-compose.yml`
(0,5 a 1,6 s; 0,5 sube a ~3 núcleos y da recuadros más estables), o se detiene: `docker compose stop analitica`.

Créditos: videos de [intel-iot-devkit/sample-videos](https://github.com/intel-iot-devkit/sample-videos) (CC BY 4.0), escalados a
640×360 y 10 cuadros por segundo. Modelo [YOLOX-s](https://github.com/Megvii-BaseDetection/YOLOX) (Apache 2.0).

## Laboratorio · Etapa 5 (todos los módulos con datos)

`csc-sim/etapa5.py` llena los módulos de Zabbix que el resto no usaba. Todo es ficticio y se recrea al arrancar `csc-sim`.

| Módulo de Zabbix | Qué muestra | Pieza |
|---|---|---|
| **APM** (Trazas, Métricas, Logs) | 10 servicios: portal ciudadano → API → CAD → BD, VMS, LPR, ECU 911. Lentitud y errores siguen a las fallas activas | `apm` (OpenTelemetry) → `proxy-csc:4317` → **ClickHouse 26.8** |
| Notificaciones y registro de acciones | Correos de alarmas, recuperaciones y escalamiento | **Mailpit** `http://localhost:8025` |
| Usuarios y grupos | 6 usuarios ficticios: operadores, supervisión, Dirección (contraseña en `.env`, `ZBX_LAB_CLAVE_USUARIOS`) | — |
| Acciones | Problemas (graves → supervisión, escala a Dirección a los 20 min sin reconocer; medias → operadores), servicio, descubrimiento, autorregistro e internas | — |
| Autorregistro | 3 servidores reales (`agente-srv-*`) que se registran solos con la plantilla Linux | Agente Zabbix 2 |
| Descubrimiento | Barrido de la red del CSC cada 10 min (ICMP y puertos) | proxy-csc |
| Monitoreo web | Mosaico, bitácora, video HLS y buzón, cada minuto | host `WEB-LAB` |
| Mantenimiento | Mensual del CAD, semanal de la red, uno en curso (PTZ rurales), uno terminado y uno programado | — |
| Correlación, grupo de proxies, conector | 2 reglas (1 activa), grupo «Centrales CSC Ibarra», conector de eventos hacia `fallas` | — |
| **Reporte estratégico** | Dashboard de 5 páginas: resumen ejecutivo, capacidad, operación, analítica, energía y seguridad | — |
| Reportes programados | PDF diario y semanal (lunes 08:00) a Supervisión y Dirección | **zabbix-web-service** |

Notas: la telemetría de Zabbix 8.0 exige ClickHouse 26.8.17.4 o posterior (con 25.x o 26.3 rechaza cada inserción). Solo los roles
de tipo Administrador pueden gestionar reportes programados: por eso Supervisión y Dirección usan el rol «CSC · Supervisión y
Dirección», limitado por los permisos de su grupo. La primera ejecución de un reporte nuevo queda para el día siguiente.

## Herramientas de la demo

| Comando | Qué hace |
|---|---|
| `lab/demo.sh fibra` | Corte de fibra en FDT-003: alarma en Zabbix, traceroute, una sola falla en la bitácora, correo a Supervisión; Enter repara y espera el cierre |
| `lab/demo.sh anillo` | Corte del enlace E01: el traceroute muestra el reenrutamiento por el otro lado del anillo |
| `lab/demo.sh aglomeracion` | Baja el umbral de personas en CAM-U101 para mostrar la alerta de la analítica |
| `lab/reporte-pdf.sh` | Reporte ejecutivo de SLA en PDF con marca OSC y QR de verificación en cada página |
| `lab/modo.sh liviano` / `completo` | Apaga o enciende video, analítica y APM (de ~370 % a ~10 % de CPU), con mantenimiento en Zabbix para no generar alarmas falsas |
| `docker compose run --rm csc-sim python historia_lab.py` | Carga 7 días de historia de la analítica (Zabbix) y del APM (ClickHouse) |

- `demo.sh` apaga las fallas al azar mientras corre y, al terminar o con Ctrl+C, deja `escenarios.json` y Zabbix como estaban.
  Las fallas de la demo son reales para el SLA simulado: cada ensayo de `anillo` gasta presupuesto de indisponibilidad.
  El de `fibra` (corte de FDT, del cliente) se registra como afectación de terceros y no baja el SLA.
- **Marca OSC en Zabbix:** logos y pie de página propios (`lab/marca/`, función oficial de cambio de marca de Zabbix). Los PDF
  programados por Zabbix muestran el dashboard sin esa marca; el PDF con marca OSC es el de `lab/reporte-pdf.sh`.
- **Verificación:** el QR apunta a `http://localhost:8090/v/<código firmado>` (HMAC con `VERIFICACION_CLAVE` de `.env`), que muestra
  emisor, estado y la huella SHA-256 del PDF, sin su contenido. Para un despliegue real se define `VERIFICACION_URL` con la dirección pública.
- La analítica histórica no pasa de 7 días: TimescaleDB comprime lo anterior y Zabbix descarta lo que llega a periodos comprimidos.

## Instalación

```bash
cd ~/zabbix
unzip ~/Downloads/csc-sim.zip          # crea la carpeta csc-sim/ y reemplaza docker-compose.yml
echo 'ZBX_PASSWORD=TU_CONTRASEÑA_DE_ADMIN' > .env   # la contraseña con la que entras a la web
docker compose up -d --build
docker compose logs -f csc-sim
```

El primer arranque tarda 2–3 minutos: crea todo por la API y luego empieza a enviar datos cada 30 s.

## Historia de 60 días y SLA

`historico.py` recrea todo y carga 60 días de datos sintéticos en orden cronológico (≈ 24 M de valores, 20–40 min):

```bash
docker compose stop csc-sim
docker compose run --rm csc-sim python historico.py            # agrega --simular para ver solo la agenda
docker compose up -d csc-sim
```

- La compresión de TimescaleDB se apaga durante la carga y se reactiva al final: con ella activa, Zabbix acepta
  los datos de más de 7 días pero los descarta sin guardarlos.
- 411 eventos: fallas menores (cámaras, switches de nodo, degradación óptica, BD lenta, cortes de energía con respaldo…)
  y 6 incidentes que suman 24 min; el corte de FDT-007 y la caída de OLT-002 (12 min) son del cliente y quedan fuera, así que
  cuentan 12 min → **SLA global ≈ 99.986 %**, que cumple la meta de 99.97 % también mes a mes.
- Un mantenimiento programado de 40 min (actualización del CAD) queda **excluido** del SLA.
- SLA en Zabbix: *Services → SLA report* y el dashboard «CSC Ibarra · SLA e histórico».

## Reporte ejecutivo

```bash
docker compose run --rm csc-sim python reporte.py            # --dias 30 para otro periodo
```

Genera `csc-sim/reportes/Reporte_SLA_CSC_Ibarra_<fecha>.html` con el SLA global y mensual, el SLA por servicio,
los incidentes con impacto, la disponibilidad diaria de cámaras, el video recibido, el MTTR por severidad y los problemas
más frecuentes. Se abre con doble clic y se imprime a PDF desde el navegador.
Incluye una sección aparte de **afectaciones de terceros**: incidencias por causa, equipo, duración, ticket de GLPI y el SLA
que habría resultado si contaran (solo referencial).


## Escenarios de falla

Edita `csc-sim/escenarios.json` mientras corre. Se relee en cada ciclo, así que no hay que reiniciar nada.

- `"auto": true` dispara fallas aleatorias realistas (unas 7 por hora, máximo 4 a la vez). `"intensidad": 3` las triplica.
  El modo automático no genera fallas con impacto en el SLA; esas se disparan a mano.
- En `eventos` agregas fallas manuales. Con `"activo": false` quedan pausadas.

| tipo | objetivo | efecto |
|---|---|---|
| `corte_fdt` | FDT-001 … FDT-010 | cae todo lo que cuelga del gabinete (Rx −40 dBm) |
| `corte_fat` | FAT-001-01 … | cae la cámara de ese FAT |
| `degradacion_optica` | FDT-xxx o FAT-xxx-yy (`"db": 6`) | baja la potencia Rx; con más de 9 dB las cámaras empiezan a caer |
| `camara_caida` / `camara_sin_video` / `camara_sin_grabar` | CAM-U001 … CAM-R040 | falla puntual |
| `corte_enlace` | ENL-E01, ENL-E02, ENL-E03 | el tráfico se reenruta por el otro lado del anillo; con dos cortes, una central queda aislada |
| `falla_switch_nodo` | SWN-U046, SWN-R001 … | cae el switch PoE del nodo y su cámara (la ONT sigue arriba) |
| `caida_router` / `caida_olt` | RTR-SAI-01 / OLT-002 … | cae la central completa |
| `corte_enlace` / `caida_ecu911` / `integracion_ecu911_caida` | ENL-ECU911 / SIS-ECU911-IBARRA | interconexión con el ECU 911 (afecta el SLA) |
| `latencia_alta` | ENL-E01..E03, ENL-ECU911, WAN-ISP-01/02 o una cámara (`"ms": 120`) | suma latencia; se ve en ping, traceroute y gráficas |
| `perdida_paquetes` | los mismos (`"pct": 30`) | pérdida intermitente de paquetes |
| `icmp_bloqueado` | cualquier equipo con IP | no responde ping, pero sigue operativo |
| `bucle_enrutamiento` | SAI, CAR | la central queda inalcanzable desde el CSC; traceroute muestra el bucle |
| `falla_energia` | CSC, SAI, CAR | las baterías se descargan (45 min) y luego cae la central; en el CSC arranca el generador |
| `falla_generador` | GEN-CSC-01 | junto con `falla_energia` en CSC: la UPS se agota en 25 min |
| `caida_isp` | WAN-ISP-01 / WAN-ISP-02 | el tráfico pasa al otro ISP |
| `ataque_firewall` / `caida_firewall` | FW-CSC-01 | sesiones y CPU disparadas / conmutación HA |
| `db_lenta` / `db_caida` / `replica_atrasada` | DB-… | la app dependiente se pone lenta o cae |
| `app_lenta` / `app_caida` | APP-CAD, APP-PORTAL, … | tiempo de respuesta / disponibilidad |
| `servidor_vms_caido` | SRV-VMS-REC-01..03 | un tercio de las cámaras deja de grabar |
| `disco_lleno` / `falla_disco` | STG-NAS-01 o un servidor | capacidad / disco con falla |
| `temperatura_alta` / `puerta_abierta` | AMB-DC-CSC | ambiente del centro de datos |

Ejemplo para una demo de corte de fibra:

```json
{"auto": false, "eventos": [{"tipo": "corte_fdt", "objetivo": "FDT-003"}]}
```

## Ping y traceroute simulados

En Zabbix: clic en el nombre de un host del CSC → *Red CSC* → *Ping simulado* o *Traceroute simulado*. Desde la terminal:

```bash
lab/ping.sh CAM-U001
lab/traceroute.sh RTR-SAI-01
```

El origen es la sala de monitoreo. La respuesta se calcula con el último ciclo del simulador (30 s), así que refleja las fallas
activas y el reenrutamiento del anillo. No se envían paquetes reales: los equipos y sus IP son ficticios. Por eso las acciones
*Ping* y *Traceroute* que trae Zabbix no sirven con estos hosts.

## Comandos útiles

```bash
docker compose logs -f csc-sim                                     # ver qué envía y qué fallas hay activas
docker compose run --rm csc-sim python provision.py --reset        # borrar y recrear todo lo del CSC
docker compose run --rm csc-sim python provision.py --solo-reset   # borrar todo lo del CSC
docker compose stop csc-sim                                        # pausar la simulación
```
