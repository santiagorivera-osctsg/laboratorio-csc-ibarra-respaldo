#!/usr/bin/env bash
# Corte del anillo: aísla una central (SAI o CAR) cortando E01+E02 (SAI) o E02+E03 (CAR).
# El proxy local sigue recolectando y, al reconectar, entrega todo lo guardado: sin huecos.
#   uso: lab/corte-anillo.sh SAI 10      (central, minutos)
cd "$(dirname "$0")/.." || exit 1
SITIO=${1:-SAI}; MIN=${2:-10}
case "$SITIO" in
  SAI) PROXY=proxy-sai; ENL='"ENL-E01","ENL-E02"' ;;
  CAR) PROXY=proxy-car; ENL='"ENL-E02","ENL-E03"' ;;
  *) echo "Central inválida: usa SAI o CAR"; exit 1 ;;
esac
RED="$(docker compose config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["networks"]["core"]["name"])')"
CID="$(docker compose ps -q "$PROXY")"
marcar() {  # $1 = true/false → agrega o quita los cortes en escenarios.json
  docker compose exec -T csc-sim python - "$1" <<PY
import json, sys
f = "/app/escenarios.json"; d = json.load(open(f)); act = sys.argv[1] == "true"
d["eventos"] = [e for e in d.get("eventos", []) if e.get("origen") != "corte-anillo"]
if act:
    d["eventos"] += [{"tipo": "corte_enlace", "objetivo": x, "origen": "corte-anillo"} for x in [$ENL]]
json.dump(d, open(f, "w"), indent=2, ensure_ascii=False)
PY
}
echo "$(date +%H:%M:%S) ✂  Corte del anillo: $SITIO aislada durante $MIN min (enlaces $ENL caídos)"
marcar true
docker network disconnect "$RED" "$CID"
echo "   $PROXY sin conexión con el servidor; sigue recibiendo datos de su central y los guarda."
echo "   Mira en Zabbix: Administration → Proxies ($PROXY sin contacto) y los enlaces en rojo en el mapa."
sleep $((MIN * 60))
echo "$(date +%H:%M:%S) 🔧 Reparación: reconecto $PROXY"
docker network connect "$RED" "$CID"
marcar false
echo "   El proxy está entregando lo acumulado. En 1–2 min revisa las gráficas de las cámaras de $SITIO:"
echo "   la línea de esos $MIN minutos aparece completa, sin hueco."
