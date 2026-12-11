"""Gestión económica sintética del CSC Ibarra en GLPI, desde la ficha de finanzas.py (lógica de PresuPlan).

    lab/glpi-historia.sh        # corre después de glpi_historia.py (los costos de los tickets usan esos tickets)

· Maestros por la API: proveedores, tipos de contrato y de presupuesto, los 6 contratos de soporte (número, inicio,
  duración, periodicidad, proveedor) y 3 presupuestos (CAPEX 2025, OPEX 2025 y OPEX 2026).
· Por SQL (se repite sin duplicar): información financiera de cada activo (compra, entrega, instalación, garantía,
  proveedor, orden de compra, guía, factura, activo fijo, valor sin IVA, depreciación lineal, presupuesto CAPEX), equipos
  cubiertos por cada contrato, costos mensuales de los contratos, costos de los tickets sintéticos (mano de obra por grupo,
  movilidad y repuestos) y el proyecto «CSC Ibarra · Implementación y operación» con fases, rubros y equipos núcleo.
· Lo del cliente (OLT, FDT, gestor de OLT) queda con valor 0 y la nota de propiedad del cliente.
Escribe el SQL en la salida estándar.
"""
import os
import sys
from datetime import date, datetime, timezone

import finanzas as fin
import glpi_catalogo as cat
import inventario as inv
from glpi_cmdb import GLPI, URL_GLPI
from glpi_historia import activos, asegurar, q

TARIFA_HORA = {"N1": 12, "CAMPO_U": 15, "CAMPO_R": 15, "RED": 22, "PLAT": 25, "APPS": 30, "TERC": 12}
MOVILIDAD = 18                            # USD por visita en sitio
REPUESTOS = [  # categoría (sufijo), USD, % de tickets que lo usan
    ("Cámara sin conexión", 65, 35), ("Switch PoE del nodo", 340, 25), ("Corte de fibra en FAT", 85, 100),
    ("Degradación óptica", 25, 60), ("Almacenamiento", 420, 100), ("Climatización", 60, 100),
    ("Mantenimiento preventivo", 120, 100),
]
CENTRALES = ("RTR-", "SW-", "FW-", "SRV-", "STG-", "DB-", "APP-", "UPS-", "GEN-", "RECT-", "ENL-", "WAN-")


def log(*a):
    print("[glpi-finanzas]", *a, file=sys.stderr, flush=True)


def d(dia):
    return None if dia is None else f"{dia:%Y-%m-%d}"


def nota(f):
    if f["del_cliente"]:
        return fin.DEL_CLIENTE
    return (f"Cuenta: {f['cuenta']} · CeCo {fin.CECO} · {fin.PAIS} · {fin.MONEDA} sin IVA ({fin.IVA:.0%}) · "
            f"caja CAPEX {'/'.join(f'{p:.0%}' for p in fin.CAJA_CAPEX)}")


# --------------------------------------------------------------------------- SQL
def infocom_sql(fichas, activos_glpi, ids, ahora):
    out = []
    for codigo, f in sorted(fichas.items()):
        a = activos_glpi.get(codigo)
        if not a:
            continue
        fila = {
            "items_id": a[1], "itemtype": a[0], "entities_id": 0, "is_recursive": 0, "buy_date": d(f["compra"]),
            "use_date": d(f["instalacion"]), "warranty_duration": f["garantia_meses"],
            "warranty_info": "Garantía de fábrica con reposición" if f["garantia_meses"] else None,
            "suppliers_id": ids["proveedores"].get(f["proveedor"], 0), "order_number": f["orden"],
            "delivery_number": f["guia"], "immo_number": f["activo"], "value": f["valor"], "warranty_value": 0,
            "sink_time": f["vida_anios"], "sink_type": 2 if f["vida_anios"] else 0, "sink_coeff": 0,
            "comment": nota(f), "bill": f["factura"],
            "budgets_id": ids["presupuestos"][fin.PPTO_CAPEX] if f["valor"] else 0, "alert": 0,
            "order_date": d(f["compra"]), "delivery_date": d(f["entrega"]), "inventory_date": d(f["instalacion"]),
            "warranty_date": d(f["instalacion"]) if f["garantia_meses"] else None, "date_mod": ahora,
            "date_creation": ahora,
        }
        cols = ",".join(fila)
        vals = ",".join(q(v) if not isinstance(v, float) else repr(v) for v in fila.values())
        upd = ",".join(f"{c}=VALUES({c})" for c in fila if c not in ("items_id", "itemtype", "date_creation"))
        out.append(f"INSERT INTO glpi_infocoms ({cols}) VALUES ({vals}) ON DUPLICATE KEY UPDATE {upd};")
    return out


def contratos_sql(fichas, activos_glpi, ids, hoy):
    contratos = ids["contratos"]
    lista = ",".join(str(i) for i in contratos.values())
    out = [f"DELETE FROM glpi_contracts_items WHERE contracts_id IN ({lista});",
           f"DELETE FROM glpi_contractcosts WHERE contracts_id IN ({lista});"]
    for codigo, f in sorted(fichas.items()):
        a = activos_glpi.get(codigo)
        if a and f["contrato"]:
            out.append(f"INSERT INTO glpi_contracts_items (contracts_id,items_id,itemtype) VALUES "
                       f"({contratos[f['contrato']]},{a[1]},{q(a[0])});")
    for nombre, (_, _, cuenta, valor, periodo, _) in fin.CONTRATOS.items():
        fechas = fin.meses(fin.INICIO_OPERACION, hoy)
        if periodo == "año":
            fechas = [x for x in fechas if x.month == fin.INICIO_OPERACION.month]
        for dia in fechas:
            fin_periodo = fin._mas_meses(dia, 12 if periodo == "año" else 1)
            out.append("INSERT INTO glpi_contractcosts (contracts_id,name,comment,begin_date,end_date,cost,"
                       "budgets_id,entities_id,is_recursive) VALUES ("
                       f"{contratos[nombre]},{q(f'{nombre} · {dia:%m/%Y}')},{q(f'Cuenta: {cuenta} · CeCo {fin.CECO}')},"
                       f"{q(d(dia))},{q(d(fin_periodo))},{valor},{ids['presupuestos'][fin.ppto_opex(dia)]},0,1);")
    return out


def tickets_sql(ids):
    """Costo de cada ticket sintético: horas × tarifa del grupo, movilidad si hubo visita y repuestos por categoría."""
    tarifa = " ".join(f"WHEN {ids['grupos'][g]} THEN {v}" for g, v in TARIFA_HORA.items())
    campo = ",".join(str(ids["grupos"][g]) for g in ("CAMPO_U", "CAMPO_R", "RED"))
    repuesto = " ".join(f"WHEN c.completename LIKE {q('%' + nombre)} THEN IF(MOD(t.id*37,100)<{pct},{usd},0)"
                        for nombre, usd, pct in REPUESTOS)
    ppto = (f"IF(YEAR(t.date)=2025,{ids['presupuestos'][fin.PPTO_OPEX_2025]},"
            f"{ids['presupuestos'][fin.PPTO_OPEX_2026]})")
    sub = f"(SELECT id FROM glpi_tickets WHERE externalid LIKE '{cat.MARCA}%')"
    return [
        f"DELETE FROM glpi_ticketcosts WHERE tickets_id IN {sub};",
        "INSERT INTO glpi_ticketcosts (tickets_id,name,comment,begin_date,end_date,actiontime,cost_time,cost_fixed,"
        "cost_material,budgets_id,entities_id) "
        f"SELECT t.id,'Atención de la mesa de servicio',CONCAT('CeCo {fin.CECO} · ',IFNULL(c.completename,'')),"
        "DATE(t.date),DATE(IFNULL(t.solvedate,t.date)),t.actiontime,"
        f"CASE gt.groups_id {tarifa} ELSE 12 END,"
        f"IF(gt.groups_id IN ({campo}) AND c.completename NOT LIKE {q(cat.TERCEROS + '%')},{MOVILIDAD},0),"
        f"CASE WHEN c.completename LIKE {q(cat.TERCEROS + '%')} THEN 0 {repuesto} ELSE 0 END,{ppto},0 "
        "FROM glpi_tickets t JOIN glpi_groups_tickets gt ON gt.tickets_id=t.id AND gt.type=2 "
        f"LEFT JOIN glpi_itilcategories c ON c.id=t.itilcategories_id WHERE t.externalid LIKE '{cat.MARCA}%';",
    ]


def proyecto_sql(fichas, activos_glpi, ids, hoy, ahora):
    sub = f"(SELECT id FROM glpi_projects WHERE name={q(fin.PROYECTO)})"
    out = [f"DELETE FROM {t} WHERE projects_id IN {sub};" for t in
           ("glpi_projecttasks", "glpi_projectcosts", "glpi_items_projects")]
    out.append(f"DELETE FROM glpi_projects WHERE name={q(fin.PROYECTO)};")
    total = fin.resumen(fichas)
    contenido = (f"<p>Implementación 2025 y operación de 36 meses del Centro de Seguridad Ciudadana de Ibarra.</p>"
                 f"<p>País {fin.PAIS} · {fin.MONEDA} (TRM {fin.TRM:g}) · CeCo {fin.CECO} · IVA {fin.IVA:.0%} · renta "
                 f"{fin.RENTA:.0%}. CAPEX sin IVA: USD {total['capex']:,.0f} (equipos {total['equipos']:,.0f} + obra e "
                 f"ingeniería {total['proyecto']:,.0f}); caja 70/20/10.</p>")
    out += [
        "INSERT INTO glpi_projects (name,code,priority,entities_id,is_recursive,projects_id,projectstates_id,"
        "projecttypes_id,date,date_mod,users_id,groups_id,plan_start_date,plan_end_date,real_start_date,"
        "percent_done,auto_percent_done,show_on_global_gantt,content,comment,is_deleted,date_creation,"
        f"projecttemplates_id,is_template) VALUES ({q(fin.PROYECTO)},'CSC-IBARRA',3,0,1,0,{ids['estado_proyecto']},0,"
        f"'2025-02-01 08:00:00',{q(ahora)},{ids['responsable']},{ids['grupo_proyecto']},'2025-02-01 08:00:00',"
        f"'2028-08-31 18:00:00','2025-02-03 08:00:00',{fin.FASES[-1][3]},0,1,{q(contenido)},"
        f"'Datos sintéticos (lógica PresuPlan).',0,{q(ahora)},0,0);",
        "SET @proyecto=LAST_INSERT_ID();",
    ]
    for i, (nombre, desde, hasta, avance) in enumerate(fin.FASES):
        out.append(
            "INSERT INTO glpi_projecttasks (uuid,name,content,entities_id,is_recursive,projects_id,projecttasks_id,"
            "is_deleted,date_creation,date_mod,plan_start_date,plan_end_date,real_start_date,real_end_date,"
            "planned_duration,effective_duration,projectstates_id,auto_projectstates,projecttasktypes_id,users_id,"
            "percent_done,auto_percent_done,is_milestone,projecttasktemplates_id,is_template) VALUES ("
            f"'00000000-0000-4000-8000-{i:012d}',{q(nombre)},{q('<p>' + nombre + '</p>')},0,1,@proyecto,0,0,"
            f"{q(ahora)},{q(ahora)},{q(d(desde) + ' 08:00:00')},{q(d(hasta) + ' 18:00:00')},"
            f"{q(d(desde) + ' 08:00:00')},{q(d(hasta) + ' 18:00:00') if avance == 100 else 'NULL'},0,0,"
            f"{ids['estado_cerrado'] if avance == 100 else ids['estado_proyecto']},0,0,{ids['responsable']},"
            f"{avance},0,0,0,0);")
    costos = [(cuenta, detalle, usd, desde, hasta, fin.PPTO_CAPEX) for cuenta, detalle, usd, desde, hasta
              in fin.COSTOS_PROYECTO_CAPEX]
    for dia in fin.meses(fin.INICIO_OPERACION, hoy):
        costos += [(c, f"{det} · {dia:%m/%Y}", usd, dia, fin._mas_meses(dia, 1), fin.ppto_opex(dia))
                   for c, det, usd in fin.COSTOS_PROYECTO_MES]
        if dia.month == fin.INICIO_OPERACION.month:
            costos += [(c, f"{det} · {dia:%Y}", usd, dia, fin._mas_meses(dia, 12), fin.ppto_opex(dia))
                       for c, det, usd in fin.COSTOS_PROYECTO_ANIO]
    for cuenta, detalle, usd, desde, hasta, ppto in costos:
        out.append("INSERT INTO glpi_projectcosts (projects_id,name,comment,begin_date,end_date,cost,budgets_id,"
                   f"entities_id,is_recursive) VALUES (@proyecto,{q(detalle)},"
                   f"{q(f'Cuenta: {cuenta} · CeCo {fin.CECO} · {fin.PAIS}')},{q(d(desde))},{q(d(hasta))},{usd},"
                   f"{ids['presupuestos'][ppto]},0,1);")
    for codigo in sorted(fichas):
        a = activos_glpi.get(codigo)
        if a and codigo.startswith(CENTRALES) and not fichas[codigo]["del_cliente"]:
            out.append(f"INSERT INTO glpi_items_projects (projects_id,itemtype,items_id) VALUES (@proyecto,"
                       f"{q(a[0])},{a[1]});")
    return out


def sql(fichas, activos_glpi, ids, hoy=None):
    hoy = hoy or date.today()
    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    out = ["SET NAMES utf8mb4;", "START TRANSACTION;"]
    out += infocom_sql(fichas, activos_glpi, ids, ahora)
    out += contratos_sql(fichas, activos_glpi, ids, hoy)
    out += tickets_sql(ids)
    out += proyecto_sql(fichas, activos_glpi, ids, hoy, ahora)
    return "\n".join(out + ["COMMIT;"]) + "\n"


# --------------------------------------------------------------------------- maestros por la API
def maestros(glpi):
    ids = {}
    asegurar(glpi, "Supplier", [{"name": n, "comment": c, "entities_id": 0, "is_recursive": 1}
                                for n, c in cat.PROVEEDORES + fin.PROVEEDORES_NUEVOS])
    ids["proveedores"] = {x["name"]: x["id"] for x in glpi.todos("Supplier")}
    tipos_c = asegurar(glpi, "ContractType", [{"name": t} for t in sorted({c[1] for c in fin.CONTRATOS.values()})])
    tipos_p = asegurar(glpi, "BudgetType", [{"name": t} for t in sorted({p[1] for p in fin.PRESUPUESTOS})])
    contratos = asegurar(glpi, "Contract", [{"name": n, "entities_id": 0, "is_recursive": 1} for n in fin.CONTRATOS])
    glpi.actualizar("Contract", [{
        "id": contratos[n], "num": fin.NUMERO_CONTRATO[n], "contracttypes_id": tipos_c[tipo],
        "begin_date": d(fin.INICIO_OPERACION), "duration": duracion, "notice": 3,
        "periodicity": 12 if periodo == "año" else 1, "billing": 12 if periodo == "año" else 1, "renewal": 1,
        "comment": f"Proveedor: {prov}. Cuenta del presupuesto: {cuenta} · CeCo {fin.CECO} · {fin.PAIS}. "
                   f"USD {valor:,} por {periodo}, sin IVA."}
        for n, (prov, tipo, cuenta, valor, periodo, duracion) in fin.CONTRATOS.items()])
    ligados = {(x["contracts_id"], x["suppliers_id"]) for x in glpi.todos("Contract_Supplier")}
    faltan = [{"contracts_id": contratos[n], "suppliers_id": ids["proveedores"][c[0]]}
              for n, c in fin.CONTRATOS.items() if (contratos[n], ids["proveedores"][c[0]]) not in ligados]
    if faltan:
        glpi.crear("Contract_Supplier", faltan)
    ids["contratos"] = {n: contratos[n] for n in fin.CONTRATOS}
    presupuestos = asegurar(glpi, "Budget", [{"name": n, "entities_id": 0, "is_recursive": 1} for n, *_ in
                                             fin.PRESUPUESTOS])
    glpi.actualizar("Budget", [{"id": presupuestos[n], "budgettypes_id": tipos_p[tipo], "begin_date": d(desde),
                                "end_date": d(hasta), "value": valor,
                                "comment": f"{fin.PAIS} · {fin.MONEDA} sin IVA · CeCo {fin.CECO} · lógica PresuPlan"}
                               for n, tipo, desde, hasta, valor in fin.PRESUPUESTOS])
    ids["presupuestos"] = {n: presupuestos[n] for n, *_ in fin.PRESUPUESTOS}
    estados = {x["name"]: x["id"] for x in glpi.todos("ProjectState")}
    ids["estado_proyecto"], ids["estado_cerrado"] = estados.get("Processing", 2), estados.get("Closed", 3)
    usuarios = {x["name"]: x["id"] for x in glpi.todos("User")}
    grupos = {x["name"]: x["id"] for x in glpi.todos("Group")}
    ids["responsable"] = usuarios.get("fernando.ruiz", 0)
    ids["grupo_proyecto"] = grupos.get(cat.GRUPOS["PLAT"], 0)
    ids["grupos"] = {k: grupos[v] for k, v in cat.GRUPOS.items()}
    return ids


def main():
    glpi = GLPI(URL_GLPI, os.environ["GLPI_APP_TOKEN"], os.environ["GLPI_CMDB_TOKEN"])
    glpi.abrir()
    try:
        ids = maestros(glpi)
        activos_glpi = activos(glpi)
    finally:
        glpi.cerrar()
    fichas = fin.fichas(inv.hosts())
    r = fin.resumen(fichas)
    log(f"{len(fichas)} fichas · CAPEX sin IVA USD {r['capex']:,.0f} · {len(fin.CONTRATOS)} contratos · "
        f"{len(fin.PRESUPUESTOS)} presupuestos")
    sys.stdout.write(sql(fichas, activos_glpi, ids))


if __name__ == "__main__":
    main()
