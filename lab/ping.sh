#!/usr/bin/env bash
# Ping simulado desde la sala de monitoreo, según las fallas activas.
#   uso: lab/ping.sh CAM-U001
cd "$(dirname "$0")/.." || exit 1
docker compose exec -T csc-sim python diagnostico.py ping "$@"
