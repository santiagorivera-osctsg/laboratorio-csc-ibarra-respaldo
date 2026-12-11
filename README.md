# Laboratorio CSC Ibarra

Simulación del Centro de Seguridad Ciudadana de Ibarra sobre Zabbix 8.0: 145 cámaras con datos ficticios, red GPON e IP/MPLS,
video de muestra con conteo de personas y vehículos, y registro de fallas en una copia local de la bitácora.

| Servicio | Dirección |
|---|---|
| Zabbix | http://localhost:8080 |
| Mosaico con las 5 cámaras de video | http://localhost:8090 |
| Bitácora local · Fallas técnicas | http://localhost:8091 |
| Buzón de correo de Zabbix (Mailpit) | http://localhost:8025 |
| Mesa de ayuda GLPI (opcional, `lab/glpi.sh`) | http://localhost:8092 |

## Arranque

```bash
cp .env.example .env          # y escribir la contraseña de Admin de Zabbix (en una instalación nueva es «zabbix»)
lab/descargar-analitica.sh    # videos de muestra y modelo de detección (51 MB)
docker compose up -d --build
docker compose logs -f csc-sim
```

En una instalación nueva, el primer arranque carga 60 días de historia sintética (20–40 min).

## Demo

```bash
lab/demo.sh fibra          # corte de fibra paso a paso (también: anillo, aglomeracion)
lab/reporte-pdf.sh         # reporte ejecutivo en PDF con marca OSC y QR de verificación
lab/modo.sh liviano        # apaga video, analítica y APM para ahorrar recursos (lab/modo.sh completo para volver)
```

## Mesa de ayuda (GLPI)

```bash
lab/glpi.sh                # arranca GLPI 11, lo asegura y lo conecta con Zabbix (se puede repetir)
lab/glpi.sh estado         # últimos tickets
lab/camara-real.sh off CAM-U101   # prueba: ticket en ~1 min; con «on» queda resuelto solo
```

Cada alarma alta o crítica de los equipos del CSC abre un ticket con la integración oficial de Zabbix 8; cuando Zabbix
confirma la recuperación, el ticket queda resuelto. Usuario `glpi`, clave `GLPI_CLAVE` de `.env` (la crea el script).

El servicio `glpi-cmdb` copia a GLPI, cada minuto, todo lo que Zabbix vigila: 495 equipos con su clase (cámaras como
periféricos; ONT, switches PoE, OLT, routers y firewalls como equipos de red; servidores, FDT, energía y enlaces), el árbol
de ubicaciones con coordenadas (Ibarra > zona > nodo de cada cámara), los 13 servicios de negocio como appliances con sus
equipos y el estado «Con alarma activa» mientras haya una alarma alta o crítica. Cada ticket queda vinculado a su equipo.
Una falla de nodo abre un solo ticket, el de la causa raíz (el ticket se abre al minuto; si otra alarma del mismo nodo
llega tarde, queda como duplicado del primero). `lab/respaldo.sh` incluye la base y los datos de GLPI.
Zabbix es la fuente: lo que se edite a mano en esos activos se sobrescribe. GLPI usa la paleta y el logo de OSC
(`lab/glpi/osc.scss`, logos de `lab/marca/img`).

## Nube

Guía de despliegue con HTTPS, claves propias y respaldo diario: [docs/despliegue-nube.md](docs/despliegue-nube.md) (`lab/nube/instalar.sh`).

## Carpetas

| Carpeta | Contenido |
|---|---|
| `csc-sim/` | Simulador, agente SNMP, aprovisionamiento de Zabbix y registro de fallas. [Documentación completa](csc-sim/README.md) |
| `lab/` | Pruebas (alta disponibilidad, cortes, cámaras), servidor de video y mosaico |
| `bitacora/` | Copia de laboratorio de `bitacora-cesc-ibarra` (a partir de `7519087`) con la sección Fallas técnicas. Sin Supabase |

## Pruebas

```bash
docker run --rm -v "$PWD/csc-sim:/app" -w /app zabbix-csc-sim python -m unittest discover -s tests
docker run --rm -v "$PWD/csc-sim:/app" zabbix-analitica python -m unittest tests/test_analitica.py
```

Solo para uso local: la base usa una clave de laboratorio y el video (puertos 8554 y 8888) no pide contraseña.
