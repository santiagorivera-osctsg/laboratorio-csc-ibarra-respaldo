#!/usr/bin/env bash
# Prueba de conmutación del clúster HA: detiene el nodo activo y verifica que el otro tome el control.
cd "$(dirname "$0")/.." || exit 1
activo=""
for n in zabbix-server-a zabbix-server-b; do
  if docker compose exec -T "$n" zabbix_server -R ha_status 2>/dev/null | grep -q "active"; then
    linea=$(docker compose exec -T "$n" zabbix_server -R ha_status 2>/dev/null | grep -E "active" | head -1)
    case "$linea" in *zbx-nodo-a*) activo=zabbix-server-a ;; *zbx-nodo-b*) activo=zabbix-server-b ;; esac
    break
  fi
done
[ -z "$activo" ] && { echo "No pude identificar el nodo activo. Revisa: lab/estado.sh"; exit 1; }
otro=$([ "$activo" = zabbix-server-a ] && echo zabbix-server-b || echo zabbix-server-a)
echo "Nodo activo: $activo. Lo detengo a las $(date +%H:%M:%S)…"
docker compose stop "$activo"
echo "Esperando a que $otro tome el control (puede tardar hasta ~60 s)…"
for i in $(seq 1 24); do
  sleep 5
  if docker compose exec -T "$otro" zabbix_server -R ha_status 2>/dev/null | grep -E "$( [ "$otro" = zabbix-server-a ] && echo zbx-nodo-a || echo zbx-nodo-b ).*active" >/dev/null; then
    echo "✔ $otro está ACTIVO desde las $(date +%H:%M:%S) (≈ $((i*5)) s). Los proxies y el simulador se reconectan solos."
    break
  fi
done
docker compose exec -T "$otro" zabbix_server -R ha_status
read -r -p "Enter para volver a encender $activo (quedará en espera)… " _
docker compose start "$activo"
echo "Listo. Nota: la web apunta a zabbix-server-a para el estado del servidor; durante la prueba puede mostrar el aviso «Zabbix server is not running», pero sigue funcionando."
