#!/usr/bin/env bash
# Mesa de ayuda GLPI (http://localhost:8092): arranca GLPI, lo asegura y lo conecta con Zabbix. Se puede repetir.
#   lab/glpi.sh            configura todo
#   lab/glpi.sh estado     tickets abiertos por Zabbix
# Claves en .env (las crea si faltan): GLPI_DB_CLAVE, GLPI_CLAVE (usuario glpi, administrador), GLPI_ZABBIX_CLAVE,
# GLPI_APP_TOKEN y GLPI_USER_TOKEN (los usa la integración de Zabbix) y GLPI_CMDB_TOKEN (inventario desde Zabbix,
# servicio glpi-cmdb). Nunca se muestran.
set -euo pipefail
cd "$(dirname "$0")/.."

valor() { grep -m1 "^$1=" .env | cut -d= -f2-; }
consola() { docker compose exec -T -u www-data glpi php /var/www/glpi/bin/console --no-interaction "$@"; }
clave() {   # usuario, variable de .env. GLPI rechaza repetir una clave reciente: entonces ya está puesta.
  local r; r=$(docker compose exec -T -u www-data -e P="$(valor "$2")" glpi \
    sh -c "php /var/www/glpi/bin/console --no-interaction user:reset_password $1 -p \"\$P\"" 2>&1) && return 0
  grep -Eq "used too recently|usó muy recientemente" <<<"$r" && return 0    # el mensaje sale en el idioma de GLPI
  echo "no se pudo poner la clave de $1: $(grep -v '^$' <<<"$r" | head -2)"; return 1
}

export COMPOSE_PROFILES=mesa
if [ "${1:-}" = "estado" ]; then
  docker compose exec -T glpi-db sh -c 'mariadb -uglpi -p"$MARIADB_PASSWORD" glpi -e "SET time_zone=\"America/Guayaquil\";
    SELECT id, status AS estado, LEFT(name,70) AS titulo, date AS abierto FROM glpi_tickets
    WHERE is_deleted=0 ORDER BY id DESC LIMIT 15"'
  exit 0
fi

for v in GLPI_DB_CLAVE GLPI_CLAVE GLPI_ZABBIX_CLAVE GLPI_APP_TOKEN GLPI_USER_TOKEN GLPI_CMDB_TOKEN; do
  [ -n "$(valor $v)" ] || { echo "$v=$(openssl rand -hex 20)" >> .env; echo "· $v creada en .env"; }
done

grep -q "^COMPOSE_PROFILES=.*mesa" .env || { echo "COMPOSE_PROFILES=mesa" >> .env; echo "· perfil mesa activado en .env"; }
docker compose up -d glpi-db glpi
echo "· esperando a GLPI (la primera vez instala la base, ~2 min)…"
for i in $(seq 1 60); do
  consola config:set enable_api 1 >/dev/null 2>&1 && break
  [ "$i" = 60 ] && { echo "GLPI no terminó de arrancar: docker compose logs glpi"; exit 1; }
  sleep 5
done

# API clásica solo con tokens (sin usuario y contraseña) y enlaces correctos en los tickets
consola config:set enable_api_login_credentials 0 >/dev/null
consola config:set enable_api_login_external_token 1 >/dev/null
consola config:set url_base http://localhost:8092 >/dev/null
consola config:set palette osc >/dev/null                      # marca OSC por defecto (lab/glpi/osc.scss)
consola config:set language es_ES >/dev/null                   # interfaz en español
consola config:set is_demo_dashboards 0 >/dev/null              # panel con datos reales, no los de demostración

# Hora de Ecuador: GLPI guarda en UTC y muestra en la zona configurada. Necesita leer las zonas de MariaDB: ese permiso
# lo da root, cuya clave aleatoria dejó la imagen en su log al instalar (se usa dentro del contenedor, no se muestra).
if ! docker compose exec -T glpi-db sh -c 'mariadb -uglpi -p"$MARIADB_PASSWORD" -e "SHOW GRANTS"' | grep -q time_zone_name; then
  raiz=$(docker compose logs glpi-db 2>&1 | sed -n 's/.*GENERATED ROOT PASSWORD: //p' | tail -1 | tr -d '\r')
  [ -n "$raiz" ] || { echo "no encuentro la clave de root de glpi-db en su log: no se activa la zona horaria"; exit 1; }
  docker compose exec -T -e MYSQL_PWD="$raiz" glpi-db mariadb -uroot -e "GRANT SELECT ON mysql.time_zone_name TO 'glpi'@'%'; FLUSH PRIVILEGES;"
fi
consola database:enable_timezones >/dev/null
consola config:set timezone America/Guayaquil >/dev/null

# Usuarios: glpi con clave propia, los de demostración desactivados y uno técnico para Zabbix
clave glpi GLPI_CLAVE
for u in tech normal post-only; do consola user:disable "$u" >/dev/null 2>&1 || true; done
docker compose exec -T -u www-data -e P="$(valor GLPI_ZABBIX_CLAVE)" glpi \
  sh -c 'php /var/www/glpi/bin/console --no-interaction user:create zabbix -p "$P"' >/dev/null 2>&1 || clave zabbix GLPI_ZABBIX_CLAVE
tecnico=$(docker compose exec -T glpi-db sh -c 'mariadb -N -uglpi -p"$MARIADB_PASSWORD" glpi -e "SELECT id FROM glpi_profiles WHERE name=\"Technician\""')
consola user:grant zabbix -p "$tecnico" -r >/dev/null 2>&1 || true     # falla si ya lo tiene: no es error
# Usuario del inventario (servicio glpi-cmdb): perfil Admin para crear ubicaciones y tipos. Solo entra con su token.
docker compose exec -T -u www-data -e P="$(openssl rand -hex 24)" glpi \
  sh -c 'php /var/www/glpi/bin/console --no-interaction user:create cmdb -p "$P"' >/dev/null 2>&1 || true
admin=$(docker compose exec -T glpi-db sh -c 'mariadb -N -uglpi -p"$MARIADB_PASSWORD" glpi -e "SELECT id FROM glpi_profiles WHERE name=\"Admin\""')
consola user:grant cmdb -p "$admin" -r >/dev/null 2>&1 || true

# Tokens cifrados con la llave de GLPI. El cliente de la API solo acepta la red interna de los contenedores.
red=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.NetworkID}}{{end}}' "$(docker compose ps -q glpi)")
subred=$(docker network inspect -f '{{range .IPAM.Config}}{{.Subnet}}{{end}}' "$red")
docker compose exec -T -u www-data -e SUBRED="$subred" -e PERFIL="$tecnico" -e APP="$(valor GLPI_APP_TOKEN)" -e USR="$(valor GLPI_USER_TOKEN)" \
  -e ADMIN="$admin" -e CMDB="$(valor GLPI_CMDB_TOKEN)" glpi php -r '
  $k = file_get_contents("/var/glpi/config/glpicrypt.key");
  $cifrar = function ($s) use ($k) {
    $n = random_bytes(SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES);
    return base64_encode($n . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt($s, $n, $n, $k));
  };
  [$ip, $bits] = explode("/", getenv("SUBRED"));
  $desde = ip2long($ip) & (-1 << (32 - (int)$bits)); $hasta = $desde | ((1 << (32 - (int)$bits)) - 1);
  $db = new mysqli(getenv("GLPI_DB_HOST"), getenv("GLPI_DB_USER"), getenv("GLPI_DB_PASSWORD"), getenv("GLPI_DB_NAME"), (int)getenv("GLPI_DB_PORT"));
  $t = $cifrar(getenv("USR"));
  $perfil = (int)getenv("PERFIL");      // perfil por defecto: la API inicia sesión con él (Self-Service no resuelve tickets)
  $q = $db->prepare("UPDATE glpi_users SET api_token=?, api_token_date=NOW(), profiles_id=? WHERE name=\"zabbix\"");
  $q->bind_param("si", $t, $perfil); $q->execute();
  $t = $cifrar(getenv("CMDB")); $perfil = (int)getenv("ADMIN");
  $q = $db->prepare("UPDATE glpi_users SET api_token=?, api_token_date=NOW(), profiles_id=? WHERE name=\"cmdb\"");
  $q->bind_param("si", $t, $perfil); $q->execute();
  $nombre = "Zabbix (red interna del laboratorio)"; $a = $cifrar(getenv("APP"));
  $q = $db->prepare("SELECT id FROM glpi_apiclients WHERE name=?"); $q->bind_param("s", $nombre); $q->execute();
  $fila = $q->get_result()->fetch_row();
  if ($fila) {
    $q = $db->prepare("UPDATE glpi_apiclients SET is_active=1, ipv4_range_start=?, ipv4_range_end=?, app_token=?, app_token_date=NOW() WHERE id=?");
    $q->bind_param("iisi", $desde, $hasta, $a, $fila[0]);
  } else {
    $q = $db->prepare("INSERT INTO glpi_apiclients (entities_id, is_recursive, name, is_active, ipv4_range_start, ipv4_range_end, app_token, app_token_date, date_creation, date_mod) VALUES (0, 1, ?, 1, ?, ?, ?, NOW(), NOW(), NOW())");
    $q->bind_param("siis", $nombre, $desde, $hasta, $a);
  }
  $q->execute();
'
echo "· GLPI asegurado: API solo con tokens desde ${subred}, usuarios de demostración desactivados"

docker compose exec -T -e GLPI_APP_TOKEN="$(valor GLPI_APP_TOKEN)" -e GLPI_USER_TOKEN="$(valor GLPI_USER_TOKEN)" \
  csc-sim python - < csc-sim/glpi_zbx.py          # por stdin: no hace falta reconstruir la imagen de csc-sim
docker compose up -d --build glpi-cmdb           # inventario de GLPI desde Zabbix (equipos, servicios, tickets)
echo "Listo: GLPI en http://localhost:8092 (usuario glpi, clave GLPI_CLAVE de .env). Prueba: lab/camara-real.sh off CAM-U101"
