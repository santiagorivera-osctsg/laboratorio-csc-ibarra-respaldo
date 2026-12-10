#!/usr/bin/env bash
# Instala el laboratorio en una máquina en la nube (Ubuntu con Docker). Uso:
#   lab/nube/instalar.sh lab.miempresa.com admin@miempresa.com
# Antes: los registros DNS zabbix., bitacora., mosaico. y correo.<dominio> deben apuntar a la IP de la máquina,
# y el cortafuegos debe permitir solo los puertos 80 y 443 (y 22 para administrar).
set -euo pipefail
cd "$(dirname "$0")/../.."
DOMINIO=${1:?indique el dominio base, por ejemplo lab.miempresa.com}
EMAIL=${2:?indique un correo para los avisos de los certificados}
command -v docker >/dev/null || { echo "Falta Docker: https://docs.docker.com/engine/install/ubuntu/"; exit 1; }
docker compose version >/dev/null || { echo "Falta Docker Compose v2"; exit 1; }
clave() { openssl rand -base64 24 | tr -d '/+=' | cut -c1-24; }
nuevo() { grep -q "^$1=" .env 2>/dev/null || echo "$1=$2" >> .env; }
touch .env && chmod 600 .env
nuevo ZBX_PASSWORD "$(clave)"            # Admin de Zabbix (el simulador cambia la clave de fábrica por esta)
nuevo POSTGRES_CLAVE "$(clave)"          # solo se aplica al crear la base: no cambiar después
nuevo CLICKHOUSE_CLAVE "$(openssl rand -hex 16)"
nuevo VERIFICACION_CLAVE "$(openssl rand -hex 24)"
nuevo ZBX_LAB_CLAVE_USUARIOS "$(clave)"
nuevo ACCESO_USUARIO osc
if ! grep -q "^ACCESO_CLAVE=" .env; then
  c=$(clave); echo "ACCESO_CLAVE=$c" >> .env
  h=$(docker run --rm caddy:2-alpine caddy hash-password --plaintext "$c")
  echo "ACCESO_HASH='$h'" >> .env               # entre comillas simples: el hash lleva '$'
fi
sed -i.bak "/^DOMINIO=/d;/^ACME_EMAIL=/d" .env && rm -f .env.bak
echo "DOMINIO=$DOMINIO" >> .env; echo "ACME_EMAIL=$EMAIL" >> .env
lab/descargar-analitica.sh
docker compose -f docker-compose.yml -f docker-compose.nube.yml up -d --build
cat <<FIN

Instalado. En unos minutos (el primer arranque carga 60 días de historia, 20–40 min):
  https://zabbix.$DOMINIO      usuario Admin, contraseña ZBX_PASSWORD de .env
  https://bitacora.$DOMINIO    acceso ACCESO_USUARIO / ACCESO_CLAVE de .env
  https://mosaico.$DOMINIO     mismo acceso; /v/… (verificación del QR) es público
  https://correo.$DOMINIO      buzón del laboratorio, mismo acceso
Programe el respaldo diario:  crontab -e  →  30 2 * * * cd $PWD && lab/respaldo.sh >> respaldos/respaldo.log 2>&1
FIN
