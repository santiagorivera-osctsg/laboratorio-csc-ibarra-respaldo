#!/usr/bin/env bash
# Reporte ejecutivo de SLA en PDF con marca OSC y QR de verificación en cada página.
#   lab/reporte-pdf.sh            # últimos 60 días
#   lab/reporte-pdf.sh --dias 30
# Deja el HTML y el PDF en csc-sim/reportes/ y registra la huella del PDF para la página de verificación.
set -euo pipefail
cd "$(dirname "$0")/.."
salida=$(docker compose run --rm -T csc-sim python reporte.py "$@")
echo "$salida" | grep -v "documento "
doc=$(echo "$salida" | sed -n 's/.*documento \(RPT-[0-9-]*\).*/\1/p')
[ -n "$doc" ] || { echo "No se generó el reporte."; exit 1; }
html="Reporte_SLA_CSC_Ibarra_${doc}.html"; pdf="Reporte_SLA_CSC_Ibarra_${doc}.pdf"
# Chromium del servicio de reportes de Zabbix (ya descargado): imprime el HTML a PDF sin encabezados del navegador
docker compose run --rm -T --no-deps -v "$PWD/csc-sim/reportes:/reportes" --entrypoint chromium-browser zabbix-web-service \
  --headless --no-sandbox --disable-gpu --no-pdf-header-footer --print-to-pdf="/reportes/$pdf" "file:///reportes/$html" 2>/dev/null
docker compose run --rm -T csc-sim python verificacion.py registrar "/app/reportes/$pdf" "$doc"
echo "PDF: csc-sim/reportes/$pdf"
