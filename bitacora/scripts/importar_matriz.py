"""Importa el catálogo oficial y las listas desde «MATRIZ INCIDENCIAS V01.xlsm» (solo lectura).
Uso: python3 -I scripts/importar_matriz.py "<ruta a MATRIZ INCIDENCIAS V01.xlsm>" src/data
Genera catalogo-incidencias.json (hoja CATALOGO, tabla CatalogoIncidentes) y listas.json (hoja LISTAS).
Los textos y alertas se conservan exactamente (p. ej. «Rojo» y «Roja» como en el catálogo).
"""
import json, sys, openpyxl

src, out = sys.argv[1], sys.argv[2]
wb = openpyxl.load_workbook(src, data_only=True)
cat = []
for r in wb["CATALOGO"].iter_rows(min_row=2, values_only=True):
    if not r[0]:
        continue
    cat.append({"id": r[0], "n1": str(r[1]).strip(), "n2": str(r[2]).strip(), "n3": str(r[3]).strip(),
                "captura": str(r[4]).strip(), "alerta": str(r[5]).strip(), "fila": r[6]})
ws = wb["LISTAS"]
col = lambda c: [str(v).strip() for (v,) in ws.iter_rows(min_row=2, min_col=c, max_col=c, values_only=True) if v not in (None, "")]
listas = {"evaluadores": col(5), "actitudes": col(6), "vulnerabilidad": col(7), "estados": ["Abierta", "En gestión", "Cerrada"]}
json.dump(cat, open(f"{out}/catalogo-incidencias.json", "w"), ensure_ascii=False, indent=0)
json.dump(listas, open(f"{out}/listas.json", "w"), ensure_ascii=False, indent=1)
print(len(cat), "categorías ·", len(listas["evaluadores"]), "evaluadores ·", listas["actitudes"], listas["vulnerabilidad"])
