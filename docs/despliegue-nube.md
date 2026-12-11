# Despliegue del laboratorio en la nube

Guía para montar el laboratorio CSC Ibarra en una máquina virtual con HTTPS, claves propias y respaldo diario.
Es el **laboratorio de demostración**: para la plataforma real en producción, ver «Diferencias con producción» al final.

## 1. Requisitos

| Recurso | Mínimo | Recomendado |
|---|---|---|
| Máquina virtual | 4 vCPU y 8 GB, con la analítica en modo liviano | 8 vCPU y 16 GB, todo encendido |
| Disco | 40 GB SSD | 80 GB SSD |
| Sistema | Linux x86 o ARM con Docker Engine y Docker Compose v2 | Ubuntu 24.04 LTS |
| Dominio | Un dominio o subdominio propio, por ejemplo `lab.miempresa.com` | — |
| Correo (opcional) | Un servidor SMTP para que los avisos lleguen a buzones reales | — |

Consumo medido en el laboratorio: ~2,4 núcleos (~2 son la analítica de video con un análisis por segundo; con 0,5 s eran 3,4), 5,2 GB de memoria, 5,3 GB de datos
y ~8 GB de imágenes. Oracle Cloud «Always Free» (4 núcleos ARM y 24 GB) alcanza con la analítica en modo liviano.

## 2. Preparar la máquina

1. Cree la máquina e instale Docker: https://docs.docker.com/engine/install/ubuntu/
2. Cortafuegos de la nube y de la máquina: **entrada solo 22 (administración), 80 y 443**. Nada más.
3. En el DNS del dominio, cree cuatro registros A hacia la IP pública de la máquina:
   `zabbix.<dominio>`, `bitacora.<dominio>`, `mosaico.<dominio>` y `correo.<dominio>`.
4. Copie el repositorio a la máquina: `git clone` del repositorio privado `laboratorio-csc-ibarra`.

## 3. Instalar

```bash
cd laboratorio-csc-ibarra
lab/nube/instalar.sh lab.miempresa.com admin@miempresa.com
```

El script:

- Crea `.env` (permisos 600) con claves aleatorias: Admin de Zabbix, PostgreSQL, ClickHouse, firma de los QR,
  usuarios de laboratorio y el acceso a bitácora, mosaico y buzón. Si `.env` ya existe, conserva lo que tiene.
- Baja los videos de muestra y el modelo de analítica (51 MB, con verificación de huella).
- Levanta todo con `docker-compose.yml` + `docker-compose.nube.yml`. Caddy obtiene los certificados HTTPS solo.

El primer arranque carga 60 días de historia simulada (20–40 minutos). Al terminar:

| Dirección | Acceso |
|---|---|
| `https://zabbix.<dominio>` | Usuario `Admin` y la clave `ZBX_PASSWORD` de `.env`. La clave de fábrica se reemplaza sola |
| `https://bitacora.<dominio>` | `ACCESO_USUARIO` / `ACCESO_CLAVE` de `.env` |
| `https://mosaico.<dominio>` | El mismo acceso. `/v/…` (verificación del QR) es público |
| `https://correo.<dominio>` | El mismo acceso. Solo tiene sentido si no se configuró un SMTP real |

`POSTGRES_CLAVE` solo se aplica cuando se crea la base: no la cambie después de instalar.

## 4. Correo real (opcional)

Agregue a `.env` y reinicie el simulador (`docker compose -f docker-compose.yml -f docker-compose.nube.yml up -d csc-sim`):

```
SMTP_SERVIDOR=smtp.miempresa.com
SMTP_PUERTO=587
SMTP_SEGURIDAD=starttls        # o ssl, o vacío
SMTP_USUARIO=avisos@miempresa.com
SMTP_CLAVE=…
SMTP_REMITENTE=zabbix@miempresa.com
```

Cambie también los correos de los usuarios en Zabbix por buzones reales: los del laboratorio son ficticios (`@csc-ibarra.lab`).

## 5. Respaldos

```bash
lab/respaldo.sh                                   # base de Zabbix, fallas, registro de documentos y GLPI, con huella SHA-256
crontab -e                                        # todos los días a las 02:30:
30 2 * * * cd /ruta/al/laboratorio && lab/respaldo.sh >> respaldos/respaldo.log 2>&1
```

Conserva los últimos 7 (`RESPALDO_CONSERVAR`). Con `RESPALDO_DESTINO=usuario@servidor:/ruta` en `.env`, además los copia
fuera de la máquina con rsync: hágalo, un respaldo en la misma máquina no protege de perderla.
Para restaurar: `lab/restaurar.sh respaldos/auto-AAAAMMDD-HHMMSS` (pide confirmación; reemplaza la base actual).

## 6. Comprobar

- `docker compose -f docker-compose.yml -f docker-compose.nube.yml ps`: todos los servicios arriba.
- Las cuatro direcciones abren con candado (HTTPS válido).
- `lab/demo.sh anillo --auto`: una falla de punta a punta (Zabbix, bitácora y correo).
- `lab/reporte-pdf.sh`: el QR del PDF abre `https://mosaico.<dominio>/v/…` desde un celular y dice «Documento auténtico».

## 7. Seguridad: lista de control

- [ ] Solo los puertos 22, 80 y 443 abiertos; 22 restringido a las IP de administración o por llave.
- [ ] `.env` con permisos 600 y fuera de cualquier repositorio.
- [ ] Antes de mostrar la bitácora a terceros: quitar de su copia las coordenadas reales de las cámaras y los nombres de los evaluadores.
- [ ] Respaldos copiados fuera de la máquina y una restauración de prueba hecha.
- [ ] Actualizaciones del sistema automáticas (`unattended-upgrades` en Ubuntu).

## Diferencias con producción

El laboratorio simula los equipos. La plataforma real cambia en cuatro puntos:

1. **Proxies en las centrales:** los equipos están en la red privada del CSC. Va un proxy de Zabbix en cada central
   que envía a la nube por el puerto 10051, o una VPN sitio a sitio.
2. **Video en el sitio:** el video se queda en el VMS del CSC; a la nube llegan solo estados y métricas.
3. **Analítica con GPU o en el borde:** en CPU, cada cámara analizada usa casi un núcleo.
4. **Alta disponibilidad separada:** base de datos en su propia VM (4–8 vCPU, 16–32 GB, SSD), dos VM pequeñas para
   los servidores Zabbix y otra para la web, la bitácora y los reportes.
