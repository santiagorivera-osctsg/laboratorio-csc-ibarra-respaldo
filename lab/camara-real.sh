#!/usr/bin/env bash
# Enciende o apaga una de las 5 cámaras con video RTSP real.
#   lab/camara-real.sh                 → estado de los 5 flujos
#   lab/camara-real.sh off CAM-U046    → "desconecta" la cámara (alarma real en Zabbix en ~1 min)
#   lab/camara-real.sh on  CAM-U046
cd "$(dirname "$0")/.." || exit 1
CAMS="CAM-U046 CAM-U101 CAM-U071 CAM-U078 CAM-U058"
if [ -z "$1" ]; then
  echo "Flujos RTSP reales (MediaMTX):"
  docker compose exec -T csc-sim python - <<'PY'
import requests
try:
    items = {i["name"]: i for i in requests.get("http://mediamtx:9997/v3/paths/list", timeout=3).json().get("items", [])}
except Exception as e:
    items = {}; print("  MediaMTX no responde:", e)
for c in ["CAM-U046", "CAM-U101", "CAM-U071", "CAM-U078", "CAM-U058"]:
    i = items.get(c)
    if i and i.get("ready"):
        print(f"  {c}  EN VIVO  · {i.get('bytesReceived', 0) / 1e6:8.1f} MB recibidos · {len(i.get('readers', []))} viendo"
              f"   rtsp://localhost:8554/{c}   http://localhost:8888/{c}/")
    else:
        print(f"  {c}  SIN FLUJO")
PY
  exit 0
fi
ACCION=$1; CAM=$(echo "$2" | tr '[:lower:]' '[:upper:]')
echo " $CAMS " | grep -q " $CAM " || { echo "Cámara inválida. Usa una de: $CAMS"; exit 1; }
SERV=$(echo "$CAM" | tr '[:upper:]' '[:lower:]')
case "$ACCION" in
  off) docker compose stop "$SERV" && echo "$CAM apagada. En ~1 min: «Flujo RTSP real caído» y «Puerto de cámara caído» en Zabbix." ;;
  on)  docker compose start "$SERV" && echo "$CAM encendida. El flujo vuelve en unos segundos." ;;
  *)   echo "uso: lab/camara-real.sh [off|on] CAM-U046" ;;
esac
