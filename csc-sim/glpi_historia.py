"""Historia sintética de la mesa de servicio en GLPI, coherente con los 60 días de historia de Zabbix.

    lab/glpi-historia.sh        # carga o recarga (reemplaza solo lo sintético)

· Maestros por la API (se repite sin duplicar): grupos y técnicos ficticios (sin contraseña), solicitantes, categorías,
  calendario 24×7, SLM con SLA de tiempo de atención (TTO) y de resolución (TTR) por prioridad, tipos de solución,
  categorías de tarea, proveedores, contratos y artículos de la base de conocimiento.
· Tickets por SQL, con sus fechas reales: uno por cada falla de la agenda de historico.py (misma semilla e inicio, así
  coinciden con los eventos de Zabbix) y las solicitudes del día a día (exportaciones de video, accesos, puestos de
  operador, videowall, mantenimiento preventivo). Llevan seguimientos, tareas con tiempo, solución, encuesta de
  satisfacción, equipo vinculado y SLA. Las fallas de terceros (OLT, fibra troncal, energía pública) van sin SLA y en la
  categoría de terceros. También problemas y cambios enlazados a sus tickets.
· Los tickets sintéticos llevan externalid «HIST-…»: al repetir la carga se borran y se vuelven a crear; los tickets
  reales que abre Zabbix no se tocan. Este script escribe el SQL en la salida estándar.
"""
import os
import random
import sys
import time
import uuid

import glpi_catalogo as cat
import historico
import inventario as inv
from glpi_cmdb import CAMPOS, GLPI, URL_GLPI
from zbx import API

DIA, HORA, MIN = 86400, 3600, 60
DIAS = 60
SEMILLA = 2027
ZONAS_MANTENIMIENTO = ["Urbano Centro", "Urbano Norte", "Urbano Sur", "Rural"]


def log(*a):
    print("[glpi-historia]", *a, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- plan (sin efectos: se prueba aparte)
def tercero(tipo, obj):
    if tipo in ("corte_fdt", "caida_olt", "falla_energia"):
        return True
    return tipo == "degradacion_optica" and obj.startswith(("FDT-", "OLT-"))


def host_de(tipo, obj):
    """Código del host de Zabbix (= nombre del activo en GLPI) de una falla de la agenda."""
    if tipo == "falla_energia":
        return inv.SITIOS[obj]["rect"]
    return obj


def grupo_campo(codigo):
    return "CAMPO_R" if "-R" in (codigo or "") else "CAMPO_U"


def fmt_dur(s):
    h, m = divmod(int(s) // 60, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def _hora_local(t):
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))


def _cierre(r, solve, ahora):
    """(estado, fecha de cierre): GLPI cierra solo 1 a 3 días después de resolver."""
    close = solve + r.uniform(24, 72) * HORA
    return (6, close) if close < ahora else (5, None)


def _toma(r, t, prioridad):
    """Momento en que la mesa toma el caso: casi siempre dentro del TTO; ~3 % fuera."""
    tto = cat.NIVELES[prioridad][1] * MIN
    if r.random() < 0.03:
        return t + tto + r.uniform(5, 30) * MIN
    return t + r.uniform(0.1, 0.8) * tto


def tecnico(r, grupo):
    return r.choice([t[0] for t in cat.TECNICOS if t[3] == grupo])


def ticket_alarma(r, n, ev, ahora):
    tipo, obj, t0, t1, extra, _ = ev
    titulo, categoria, prio, grupo, tsol, solucion, tarea = cat.ALARMAS[tipo]
    es_tercero = tercero(tipo, obj)
    if es_tercero and tipo == "degradacion_optica":
        categoria, grupo, tsol, tarea = cat.CAT_TERCERO_OLT, "TERC", 3, "Coordinación con tercero"
        solucion = "El cliente limpió y rehízo los empalmes de la fibra troncal; la potencia volvió al rango."
    if grupo == "CAMPO":
        grupo = grupo_campo(obj)
    codigo = host_de(tipo, obj)
    date = t0 + r.uniform(60, 120)
    take = _toma(r, date, prio)
    solve = max(t1 + r.uniform(1, 8) * MIN, take + 2 * MIN)
    estado, close = _cierre(r, solve, ahora)
    quien = tecnico(r, grupo)
    n1 = tecnico(r, "N1")
    contenido = (f"<p>Inicio: {_hora_local(t0)}<br>Equipo: {codigo}<br>Código: {codigo}<br>"
                 f"Alarma: {titulo}: {codigo}<br>Severidad: {'Disaster' if prio == 5 else 'High'}<br>"
                 f"Origen: Zabbix (historial)</p>")
    seguimientos = [(take, n1, f"Tomado por la mesa de servicio y asignado a {cat.GRUPOS[grupo]}.", False)]
    if es_tercero:
        seguimientos.append((take + r.uniform(3, 10) * MIN, quien,
                             f"{cat.TERCERO_ESCALADO.get(tipo, cat.TERCERO_ESCALADO['corte_fdt'])} "
                             f"Caso del tercero N.º {r.randint(10000, 99999)}. Fuera del SLA del CSC.", False))
    seguimientos.append((t1, "zabbix", f"Zabbix confirmó la recuperación el {_hora_local(t1)} "
                                       f"(duración {fmt_dur(t1 - t0)}).", False))
    inicio_tarea = take + r.uniform(1, 5) * MIN
    minutos = max(5, round(min((solve - inicio_tarea) / MIN, r.uniform(20, 150)) / 5) * 5)
    texto_sol = solucion.format(causa=r.choice(cat.CAUSAS_CAMARA))
    return {
        "clave": f"{cat.MARCA}A{n:04d}", "clase": "alarma", "origen": tipo, "nombre": f"{titulo}: {codigo}",
        "contenido": contenido, "categoria": categoria, "prioridad": prio, "tipo": 1, "grupo": grupo,
        "tecnico": quien, "solicitante": "zabbix", "solicitud": cat.TIPO_SOLICITUD_ZABBIX, "host": codigo,
        "date": date, "take": take, "solve": solve, "close": close, "estado": estado, "sla": not es_tercero,
        "seguimientos": seguimientos,
        "tareas": [(inicio_tarea, quien, f"{tarea}: {codigo}.", minutos, tarea, 2)],
        "solucion": (cat.TIPOS_SOLUCION[tsol], f"<p>{texto_sol}</p>", solve), "satisfaccion": None,
    }


def _detalle(r, titulo, t):
    cam = r.choice(inv.CAMARAS)["id"]
    h1 = time.localtime(t - r.uniform(2, 72) * HORA)
    plantilla = cat.DETALLE_SOLICITUD.get(titulo, cat.DETALLE_MANTENIMIENTO)
    return plantilla.format(zona=titulo.rsplit("· ", 1)[-1],
        cam=cam, h1=time.strftime("%H:%M", h1), h2=time.strftime("%H:%M", time.localtime(time.mktime(h1) + 1800)),
        fecha=time.strftime("%d/%m/%Y", h1), accion=r.choice(["el alta", "la baja"]),
        turno=r.choice(["turno A", "turno B", "turno C"]), puesto=f"OP-{r.randint(1, 12):02d}",
        falla=r.choice(cat.FALLAS_PUESTO))


def _satisfaccion(r, close):
    if close is None or r.random() > 0.75:
        return (close, None, None) if close else None
    nota = r.choices([5, 4, 3, 2, 1], [55, 30, 10, 4, 1])[0]
    return (close, close + r.uniform(1, 48) * HORA, nota)


def ticket_solicitud(r, n, t, defin, ahora, abierta=False):
    titulo, categoria, prio, grupo, quienes, (hmin, hmax), _ = defin
    if grupo == "CAMPO":
        grupo = r.choice(["CAMPO_U", "CAMPO_R"])
    quien, pide = tecnico(r, grupo), r.choice(quienes)
    take = _toma(r, t, prio)
    horas = r.uniform(hmin, hmax)
    solve = None if abierta else max(take + 10 * MIN, t + horas * HORA)
    estado, close = (r.choice([2, 3, 4]), None) if abierta else _cierre(r, solve, ahora)
    oficio = titulo.startswith("Exportación")
    seguimientos = [(take, quien, "Recibido; en atención." if not oficio else
                     "Oficio recibido y verificado; se inicia la exportación con cadena de custodia.", False)]
    if estado == 4:
        seguimientos.append((take + 2 * HORA, quien, "En espera de confirmación del solicitante.", False))
    inicio = take + r.uniform(5, 30) * MIN
    minutos = max(10, round(r.uniform(15, 120) / 5) * 5)
    tarea = "Exportación de video" if oficio else "Configuración"
    sol = None if abierta else ("Solicitud atendida", "<p>Solicitud atendida y confirmada con el solicitante.</p>"
                                if not oficio else "<p>Video exportado con huella SHA-256 y entregado con acta de "
                                                   "cadena de custodia.</p>", solve)
    return {
        "clave": f"{cat.MARCA}S{n:04d}", "clase": "solicitud", "origen": titulo, "nombre": titulo,
        "contenido": f"<p>{_detalle(r, titulo, t)}</p>", "categoria": categoria, "prioridad": prio, "tipo": 2,
        "grupo": grupo, "tecnico": quien, "solicitante": pide, "solicitud": "Written" if oficio else
        r.choice(["Phone", "E-Mail", "Helpdesk"]), "host": None, "date": t, "take": take, "solve": solve,
        "close": close, "estado": estado, "sla": True, "seguimientos": seguimientos,
        "tareas": [(inicio, quien, f"{tarea}.", minutos, tarea, 1 if abierta else 2)],
        "solucion": sol, "satisfaccion": _satisfaccion(r, close),
    }


def _hora_de_solicitud(r, d0):
    return d0 + r.choices(range(24), [1, 1, 1, 1, 1, 2, 4, 7, 9, 9, 8, 8, 7, 8, 8, 8, 7, 6, 5, 4, 3, 2, 2, 1])[0] * HORA \
        + r.uniform(0, HORA)


def solicitudes(r, inicio, fin, ahora, n0=1):
    out, n = [], n0
    for d in range(int((fin - inicio) // DIA) + 1):
        d0 = inicio + d * DIA
        for defin in cat.SOLICITUDES:
            for _ in range(_poisson(r, defin[6])):
                t = _hora_de_solicitud(r, d0)
                if t >= fin:
                    continue
                abierta = ahora - t < 48 * HORA and r.random() < 0.6
                out.append(ticket_solicitud(r, n, t, defin, ahora, abierta))
                n += 1
        if time.localtime(d0).tm_wday == 1:            # martes: mantenimiento preventivo por zona
            zona = ZONAS_MANTENIMIENTO[(d // 7) % len(ZONAS_MANTENIMIENTO)]
            titulo, categoria, prio, grupo = cat.MANTENIMIENTO
            defin = (titulo.format(zona=zona), categoria, prio, "CAMPO_R" if zona == "Rural" else "CAMPO_U",
                     ["coordinacion.csc"], (24, 70), 0)
            t = d0 + 8 * HORA
            if t < fin:
                out.append(ticket_solicitud(r, n, t, defin, ahora))
                n += 1
    return out


def _poisson(r, media):
    k, p, limite = 0, 1.0, pow(2.718281828, -media)
    while True:
        p *= r.random()
        if p <= limite:
            return k
        k += 1


def problemas_y_cambios(r, tickets, ahora, mant):
    por_origen = {}
    for t in tickets:
        por_origen.setdefault(t["origen"], []).append(t)
    problemas = []
    for nombre, origen, estado, sintoma, causa in cat.PROBLEMAS:
        ts = sorted(por_origen.get(origen, []), key=lambda x: x["date"])
        if not ts:
            continue
        date = ts[0]["date"] + DIA
        solve = (max(x["solve"] for x in ts) + 2 * DIA) if estado == 6 else None
        if solve and solve > ahora:
            solve = ahora - HORA
        problemas.append({"nombre": nombre, "origen": origen, "estado": estado, "sintoma": sintoma, "causa": causa,
                          "date": min(date, ahora - DIA), "solve": solve, "close": solve and solve + HORA,
                          "tickets": [x["clave"] for x in ts], "grupo": ts[0]["grupo"],
                          "tecnico": ts[0]["tecnico"], "hosts": sorted({x["host"] for x in ts if x["host"]})[:10]})
    cambios = []
    for nombre, origen, estado, texto in cat.CAMBIOS:
        if origen == "mantenimiento":
            date, solve, ligados = mant - 5 * DIA, mant + 40 * MIN + HORA, []
        else:
            ts = sorted(por_origen.get(origen, []), key=lambda x: x["date"])
            if not ts:
                continue
            ligados, cerrado = [ts[-1]["clave"]], estado in (5, 6)
            date = ts[-1]["date"] + 2 * HORA if cerrado else min(ts[-1]["solve"] + 3 * DIA, ahora - HORA)
            solve = ts[-1]["solve"] if cerrado else None
        cambios.append({"nombre": nombre, "origen": origen, "estado": estado,
                        "texto": texto, "date": date, "solve": solve, "close": solve and solve + DIA,
                        "tickets": ligados, "prioridad": 3})
    return problemas, cambios


def plan(eventos, inicio, fin_alarmas, fin, ahora, mant, semilla=SEMILLA):
    """Tickets, problemas y cambios sintéticos. `eventos` es la agenda de historico.py."""
    r = random.Random(semilla)
    tickets = [ticket_alarma(r, i + 1, ev, ahora) for i, ev in
               enumerate(e for e in eventos if e[0] in cat.ALARMAS and not e[4].get("mantenimiento")
                         and e[2] < fin_alarmas)]
    tickets += solicitudes(r, inicio, fin, ahora)
    tickets.sort(key=lambda t: t["date"])
    problemas, cambios = problemas_y_cambios(r, tickets, ahora, mant)
    return tickets, problemas, cambios


# --------------------------------------------------------------------------- SQL
def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return str(int(v))
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def dt(t):
    return None if t is None else time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t))      # GLPI guarda en UTC


def ins(tabla, fila):
    return f"INSERT INTO {tabla} ({','.join(fila)}) VALUES ({','.join(q(v) for v in fila.values())});"


def borrar_sql(problemas, cambios):
    sub = f"(SELECT id FROM glpi_tickets WHERE externalid LIKE '{cat.MARCA}%')"
    out = [f"DELETE FROM glpi_itilfollowups WHERE itemtype='Ticket' AND items_id IN {sub};",
           f"DELETE FROM glpi_itilsolutions WHERE itemtype='Ticket' AND items_id IN {sub};"]
    out += [f"DELETE FROM {t} WHERE tickets_id IN {sub};" for t in
            ("glpi_tickettasks", "glpi_ticketsatisfactions", "glpi_tickets_users", "glpi_groups_tickets",
             "glpi_items_tickets", "glpi_problems_tickets", "glpi_changes_tickets")]
    out.append(f"DELETE FROM glpi_tickets WHERE externalid LIKE '{cat.MARCA}%';")
    pn = ",".join(q(n) for n, *_ in cat.PROBLEMAS)
    cn = ",".join(q(n) for n, *_ in cat.CAMBIOS)
    ps, cs = f"(SELECT id FROM glpi_problems WHERE name IN ({pn}))", f"(SELECT id FROM glpi_changes WHERE name IN ({cn}))"
    out += [f"DELETE FROM {t} WHERE problems_id IN {ps};" for t in
            ("glpi_problems_users", "glpi_groups_problems", "glpi_items_problems", "glpi_problems_tickets",
             "glpi_changes_problems")]
    out += [f"DELETE FROM {t} WHERE changes_id IN {cs};" for t in
            ("glpi_changes_users", "glpi_changes_groups", "glpi_changes_tickets", "glpi_changes_problems")]
    out += [f"DELETE FROM glpi_problems WHERE name IN ({pn});", f"DELETE FROM glpi_changes WHERE name IN ({cn});"]
    return out


def ticket_sql(t, ids):
    u, prio = ids["usuarios"], t["prioridad"]
    activo = ids["activos"].get(t["host"]) if t["host"] else None
    tto, ttr = cat.NIVELES[prio][1] * MIN, cat.NIVELES[prio][2] * HORA
    acciones = sum(x[3] for x in t["tareas"]) * MIN
    fila = {
        "entities_id": 0, "name": t["nombre"], "date": dt(t["date"]), "closedate": dt(t["close"]),
        "solvedate": dt(t["solve"]), "takeintoaccountdate": dt(t["take"]),
        "date_mod": dt(t["close"] or t["solve"] or t["take"]), "users_id_lastupdater": u[t["tecnico"]],
        "status": t["estado"], "users_id_recipient": u[t["solicitante"]],
        "requesttypes_id": ids["solicitudes"][t["solicitud"]], "content": t["contenido"], "urgency": prio,
        "impact": prio, "priority": prio, "itilcategories_id": ids["categorias"][t["categoria"]], "type": t["tipo"],
        "global_validation": 1, "slas_id_ttr": ids["slas"][(prio, 0)] if t["sla"] else 0,
        "slas_id_tto": ids["slas"][(prio, 1)] if t["sla"] else 0,
        "time_to_resolve": dt(t["date"] + ttr) if t["sla"] else None,
        "time_to_own": dt(t["date"] + tto) if t["sla"] else None, "waiting_duration": 0,
        "close_delay_stat": int(t["close"] - t["date"]) if t["close"] else 0,
        "solve_delay_stat": int(t["solve"] - t["date"]) if t["solve"] else 0,
        "takeintoaccount_delay_stat": int(t["take"] - t["date"]), "actiontime": acciones, "is_deleted": 0,
        "locations_id": activo[2] if activo else 0, "date_creation": dt(t["date"]), "externalid": t["clave"],
    }
    out = [ins("glpi_tickets", fila), "SET @t=LAST_INSERT_ID();", f"SET @{t['clave'].replace('-', '_')}=@t;"]
    rel = [("glpi_tickets_users", {"users_id": u[t["solicitante"]], "type": 1, "use_notification": 0}),
           ("glpi_tickets_users", {"users_id": u[t["tecnico"]], "type": 2, "use_notification": 0}),
           ("glpi_groups_tickets", {"groups_id": ids["grupos"][t["grupo"]], "type": 2})]
    if activo:
        rel.append(("glpi_items_tickets", {"itemtype": activo[0], "items_id": activo[1]}))
    out += [_con_ticket(tabla, f) for tabla, f in rel]
    for fecha, quien, texto, privado in t["seguimientos"]:
        out.append(_con_items("glpi_itilfollowups", {
            "itemtype": "Ticket", "date": dt(fecha), "users_id": u[quien], "users_id_editor": 0,
            "content": f"<p>{texto}</p>", "is_private": int(privado), "requesttypes_id": 0, "date_mod": dt(fecha),
            "date_creation": dt(fecha), "timeline_position": 1 if quien in ("zabbix", t["solicitante"]) else 4,
            "sourceitems_id": 0, "sourceof_items_id": 0}))
    for inicio, quien, texto, minutos, categoria, estado in t["tareas"]:
        out.append(_con_ticket("glpi_tickettasks", {
            "uuid": str(uuid.UUID(int=random.Random(t["clave"] + texto).getrandbits(128))),
            "taskcategories_id": ids["tareas"][categoria], "date": dt(inicio), "users_id": u[quien],
            "users_id_editor": 0, "content": f"<p>{texto}</p>", "is_private": 0, "actiontime": minutos * MIN,
            "begin": dt(inicio), "end": dt(inicio + minutos * MIN), "state": estado, "users_id_tech": u[quien],
            "groups_id_tech": ids["grupos"][t["grupo"]], "date_mod": dt(inicio), "date_creation": dt(inicio),
            "tasktemplates_id": 0, "timeline_position": 4, "sourceitems_id": 0, "sourceof_items_id": 0}))
    if t["solucion"]:
        tipo, texto, fecha = t["solucion"]
        cerrado = t["estado"] == 6
        out.append(_con_items("glpi_itilsolutions", {
            "itemtype": "Ticket", "solutiontypes_id": ids["soluciones"][tipo], "content": texto,
            "date_creation": dt(fecha), "date_mod": dt(fecha), "date_approval": dt(t["close"]) if cerrado else None,
            "users_id": u[t["tecnico"]], "users_id_editor": 0,
            "users_id_approval": u[t["solicitante"]] if cerrado else 0, "status": 3 if cerrado else 2,
            "itilfollowups_id": None}))
    if t["satisfaccion"]:
        inicio, respuesta, nota = t["satisfaccion"]
        out.append(_con_ticket("glpi_ticketsatisfactions", {
            "type": 1, "date_begin": dt(inicio), "date_answered": dt(respuesta), "satisfaction": nota,
            "satisfaction_scaled_to_5": nota, "comment": None}))
    return out


def _con_ticket(tabla, fila):
    return _con(tabla, fila, "tickets_id", "@t")


def _con_items(tabla, fila):
    return _con(tabla, fila, "items_id", "@t")


def _con(tabla, fila, campo, var):
    cols = list(fila) + [campo]
    vals = [q(v) for v in fila.values()] + [var]
    return f"INSERT INTO {tabla} ({','.join(cols)}) VALUES ({','.join(vals)});"


def problema_sql(p, ids):
    u = ids["usuarios"]
    fila = {"name": p["nombre"], "entities_id": 0, "is_recursive": 0, "is_deleted": 0, "status": p["estado"],
            "content": f"<p>{p['sintoma']}</p>", "date_mod": dt(p["close"] or p["date"]), "date": dt(p["date"]),
            "solvedate": dt(p["solve"]), "closedate": dt(p["close"]), "users_id_recipient": u[p["tecnico"]],
            "users_id_lastupdater": u[p["tecnico"]], "urgency": 3, "impact": 3, "priority": 3,
            "itilcategories_id": 0, "causecontent": f"<p>{p['causa']}</p>", "symptomcontent": f"<p>{p['sintoma']}</p>",
            "actiontime": 0, "waiting_duration": 0, "solve_delay_stat": int(p["solve"] - p["date"]) if p["solve"] else 0,
            "close_delay_stat": int(p["close"] - p["date"]) if p["close"] else 0, "date_creation": dt(p["date"])}
    out = [ins("glpi_problems", fila), "SET @p=LAST_INSERT_ID();",
           f"SET @P_{cat.PROBLEMAS.index(next(x for x in cat.PROBLEMAS if x[0] == p['nombre']))}=@p;",
           _con("glpi_problems_users", {"users_id": u[p["tecnico"]], "type": 2, "use_notification": 0},
                "problems_id", "@p"),
           _con("glpi_groups_problems", {"groups_id": ids["grupos"][p["grupo"]], "type": 2}, "problems_id", "@p")]
    out += [_con("glpi_problems_tickets", {"tickets_id": None, "link": 1}, "problems_id", "@p")
            .replace("NULL", "@" + c.replace("-", "_"), 1) for c in p["tickets"]]
    for h in p["hosts"]:
        a = ids["activos"].get(h)
        if a:
            out.append(_con("glpi_items_problems", {"itemtype": a[0], "items_id": a[1]}, "problems_id", "@p"))
    return out


def cambio_sql(c, ids, problemas):
    u = ids["usuarios"]
    quien = tecnico(random.Random(c["nombre"]), "PLAT")
    fila = {"name": c["nombre"], "entities_id": 0, "is_recursive": 0, "is_deleted": 0, "status": c["estado"],
            "content": f"<p>{c['texto']}</p>", "date_mod": dt(c["close"] or c["date"]), "date": dt(c["date"]),
            "solvedate": dt(c["solve"]), "closedate": dt(c["close"]), "users_id_recipient": u[quien],
            "users_id_lastupdater": u[quien], "urgency": 3, "impact": 3, "priority": c["prioridad"],
            "itilcategories_id": 0, "global_validation": 1, "actiontime": 0, "waiting_duration": 0,
            "solve_delay_stat": int(c["solve"] - c["date"]) if c["solve"] else 0,
            "close_delay_stat": int(c["close"] - c["date"]) if c["close"] else 0, "date_creation": dt(c["date"])}
    out = [ins("glpi_changes", fila), "SET @c=LAST_INSERT_ID();",
           _con("glpi_changes_users", {"users_id": u[quien], "type": 2, "use_notification": 0}, "changes_id", "@c"),
           _con("glpi_changes_groups", {"groups_id": ids["grupos"]["PLAT"], "type": 2}, "changes_id", "@c")]
    out += [_con("glpi_changes_tickets", {"tickets_id": None, "link": 1}, "changes_id", "@c")
            .replace("NULL", "@" + k.replace("-", "_"), 1) for k in c["tickets"]]
    for i, p in enumerate(cat.PROBLEMAS):
        if p[1] == c["origen"] and any(x["nombre"] == p[0] for x in problemas):
            out.append(f"INSERT INTO glpi_changes_problems (changes_id,problems_id) VALUES (@c,@P_{i});")
    return out


def sql(tickets, problemas, cambios, ids):
    out = ["SET NAMES utf8mb4;", "START TRANSACTION;"] + perfiles_sql() + conocimiento_sql(ids["usuarios"]["santiago.pazmino"]) + borrar_sql(problemas, cambios)
    for t in tickets:
        out += ticket_sql(t, ids)
    for p in problemas:
        out += problema_sql(p, ids)
    for c in cambios:
        out += cambio_sql(c, ids, problemas)
    return "\n".join(out + ["COMMIT;"]) + "\n"


# --------------------------------------------------------------------------- maestros por la API
def asegurar(glpi, clase, filas, clave="name"):
    """Crea las filas que falten (por `clave`) y devuelve {clave: id}."""
    existentes = {x[clave]: x["id"] for x in glpi.todos(clase)}
    faltan = [f for f in filas if f[clave] not in existentes]
    if faltan:
        for f, i in zip(faltan, glpi.crear(clase, faltan)):
            existentes[f[clave]] = i
        log(f"{clase}: {len(faltan)} nuevos")
    return existentes


def asegurar_categorias(glpi, nombres):
    existentes = {x["completename"]: x["id"] for x in glpi.todos("ITILCategory")}
    for completo in sorted(set(nombres), key=lambda n: n.count(" > ")):
        partes = completo.split(" > ")
        for i in range(len(partes)):
            ruta = " > ".join(partes[:i + 1])
            if ruta not in existentes:
                padre = existentes[" > ".join(partes[:i])] if i else 0
                existentes[ruta] = glpi.crear("ITILCategory", [{
                    "name": partes[i], "itilcategories_id": padre, "entities_id": 0, "is_recursive": 1,
                    "is_incident": 1, "is_request": 1, "is_problem": 1, "is_change": 1}])[0]
    return existentes


def asegurar_usuarios(glpi, grupos):
    filas = [{"name": login, "firstname": nom, "realname": ape, "is_active": 1, "entities_id": 0}
             for login, nom, ape, _ in cat.TECNICOS]
    filas += [{"name": login, "firstname": nom, "realname": ape, "is_active": 1, "entities_id": 0,
               "comment": titulo} for login, nom, ape, titulo in cat.SOLICITANTES]
    usuarios = asegurar(glpi, "User", filas)        # GLPI les da Self-Service; el perfil Technician va por SQL
    miembros = {(x["users_id"], x["groups_id"]) for x in glpi.todos("Group_User")}
    faltan = [{"users_id": usuarios[lg], "groups_id": grupos[g]} for lg, _, _, g in cat.TECNICOS
              if (usuarios[lg], grupos[g]) not in miembros]
    if faltan:
        glpi.crear("Group_User", faltan)
    return usuarios


def perfiles_sql():
    """El perfil Admin de la API no puede dar Technician: se agrega aquí, como perfil por defecto de los técnicos."""
    nombres = ",".join(q(t[0]) for t in cat.TECNICOS)
    tech = "(SELECT id FROM glpi_profiles WHERE name='Technician')"
    return [f"INSERT INTO glpi_profiles_users (users_id,profiles_id,entities_id,is_recursive,is_dynamic,"
            f"is_default_profile) SELECT u.id,{tech},0,1,0,1 FROM glpi_users u WHERE u.name IN ({nombres}) AND NOT "
            f"EXISTS (SELECT 1 FROM glpi_profiles_users p WHERE p.users_id=u.id AND p.profiles_id={tech});",
            f"UPDATE glpi_profiles_users p JOIN glpi_users u ON u.id=p.users_id SET p.is_default_profile=0 "
            f"WHERE u.name IN ({nombres}) AND p.profiles_id<>{tech};",
            f"UPDATE glpi_users SET profiles_id={tech} WHERE name IN ({nombres});"]


def asegurar_sla(glpi):
    calendarios = asegurar(glpi, "Calendar", [{"name": cat.CALENDARIO, "entities_id": 0, "is_recursive": 1,
                                                "comment": "Centro de monitoreo: atención continua."}])
    cal = calendarios[cat.CALENDARIO]
    if not [s for s in glpi.todos("CalendarSegment") if s["calendars_id"] == cal]:
        glpi.crear("CalendarSegment", [{"calendars_id": cal, "entities_id": 0, "is_recursive": 1, "day": d,
                                        "begin": "00:00:00", "end": "24:00:00"} for d in range(7)])
    slm = asegurar(glpi, "SLM", [{"name": cat.SLM, "entities_id": 0, "is_recursive": 1, "calendars_id": cal,
                                  "comment": "Tiempos de atención y resolución de la mesa del CSC (24×7). Las fallas "
                                             "de terceros no llevan SLA."}])[cat.SLM]
    filas = []
    for prio, (nombre, tto, ttr) in cat.NIVELES.items():
        filas.append({"name": f"Prioridad {nombre.lower()} · atención {tto} min", "type": 1, "number_time": tto,
                      "definition_time": "minute", "slms_id": slm, "calendars_id": cal, "entities_id": 0,
                      "is_recursive": 1})
        filas.append({"name": f"Prioridad {nombre.lower()} · resolución {ttr} h", "type": 0, "number_time": ttr,
                      "definition_time": "hour", "slms_id": slm, "calendars_id": cal, "entities_id": 0,
                      "is_recursive": 1})
    slas = asegurar(glpi, "SLA", filas)
    return {(p, f["type"]): slas[f["name"]] for p, f in zip([p for p in cat.NIVELES for _ in (0, 1)], filas)}


def asegurar_proveedores(glpi):
    prov = asegurar(glpi, "Supplier", [{"name": n, "comment": c, "entities_id": 0, "is_recursive": 1}
                                       for n, c in cat.PROVEEDORES])
    contratos = asegurar(glpi, "Contract", [{"name": n, "entities_id": 0, "is_recursive": 1, "duration": meses,
                                             "begin_date": "2026-01-01", "comment": f"Proveedor: {p}"}
                                            for n, p, meses in cat.CONTRATOS])
    ligados = {(x["contracts_id"], x["suppliers_id"]) for x in glpi.todos("Contract_Supplier")}
    faltan = [{"contracts_id": contratos[n], "suppliers_id": prov[p]} for n, p, _ in cat.CONTRATOS
              if (contratos[n], prov[p]) not in ligados]
    if faltan:
        glpi.crear("Contract_Supplier", faltan)


def conocimiento_sql(autor):
    """Base de conocimiento por SQL: la API no deja publicar para la entidad y sin eso no ve los artículos (duplicaría)."""
    nombres = ",".join(q(n) for n, _ in cat.CONOCIMIENTO)
    viejos = f"(SELECT id FROM glpi_knowbaseitems WHERE name IN ({nombres}))"
    out = [f"DELETE FROM glpi_entities_knowbaseitems WHERE knowbaseitems_id IN {viejos};",
           f"DELETE FROM glpi_knowbaseitems WHERE name IN ({nombres});"]
    for nombre, texto in cat.CONOCIMIENTO:
        out += [ins("glpi_knowbaseitems", {"name": nombre, "answer": texto, "is_faq": 1, "users_id": autor,
                                           "view": 0, "date_creation": dt(time.time()), "date_mod": dt(time.time())}),
                "INSERT INTO glpi_entities_knowbaseitems (knowbaseitems_id,entities_id,is_recursive) "
                "VALUES (LAST_INSERT_ID(),0,1);"]
    return out


def activos(glpi):
    """{código del host: (clase, id, ubicación)} de lo que glpi-cmdb ya sincronizó."""
    out = {}
    for clase in CAMPOS:
        if clase == "Supplier":
            continue
        for x in glpi.todos(clase):
            out.setdefault(x["name"], (clase, x["id"], x.get("locations_id") or 0))
    return out


def maestros(glpi, tickets):
    grupos = asegurar(glpi, "Group", [{"name": n, "entities_id": 0, "is_recursive": 1, "is_assign": 1,
                                       "is_requester": 1, "is_watcher": 1, "is_notify": 1} for n in cat.GRUPOS.values()])
    ids = {"grupos": {k: grupos[v] for k, v in cat.GRUPOS.items()}}
    ids["usuarios"] = asegurar_usuarios(glpi, ids["grupos"])
    ids["categorias"] = asegurar_categorias(glpi, [t["categoria"] for t in tickets])
    ids["slas"] = asegurar_sla(glpi)
    ids["solicitudes"] = asegurar(glpi, "RequestType", [{"name": cat.TIPO_SOLICITUD_ZABBIX, "is_active": 1,
                                                         "is_ticketheader": 1, "is_itilfollowup": 1}])
    ids["soluciones"] = asegurar(glpi, "SolutionType", [{"name": n, "entities_id": 0, "is_recursive": 1}
                                                        for n in cat.TIPOS_SOLUCION])
    ids["tareas"] = asegurar(glpi, "TaskCategory", [{"name": n, "entities_id": 0, "is_recursive": 1}
                                                    for n in cat.CATEGORIAS_TAREA])
    asegurar_proveedores(glpi)
    ids["activos"] = activos(glpi)
    return ids


# --------------------------------------------------------------------------- principal
def periodo(api):
    """Inicio real de la historia de Zabbix: la ventana del CAD se creó en inicio + 27 días + 2 h."""
    s = next(x for x in api.call("sla.get", {"output": ["name"], "selectExcludedDowntimes": "extend"})
             if x["name"].startswith("SLA global"))
    mant = next(int(x["period_from"]) for x in s["excluded_downtimes"] if x["name"].startswith("Mantenimiento"))
    return mant - 27 * DIA - 2 * HORA, mant


def main():
    api = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
    api.login()
    inicio, mant = periodo(api)
    ahora = time.time()
    fin_alarmas = inicio + DIAS * DIA
    glpi = GLPI(URL_GLPI, os.environ["GLPI_APP_TOKEN"], os.environ["GLPI_CMDB_TOKEN"])
    glpi.abrir()
    try:
        reales = [x for x in glpi.todos("Ticket") if not (x.get("externalid") or "").startswith(cat.MARCA)]
        fin = min([time.mktime(time.strptime(x["date"], "%Y-%m-%d %H:%M:%S")) for x in reales] or [ahora])
        # alarmas hasta el primer ticket real que abrió Zabbix; solicitudes de la mesa hasta hoy
        tickets, problemas, cambios = plan(historico.agenda(inicio, fin_alarmas), inicio, min(fin_alarmas, fin),
                                           ahora, ahora, mant)
        ids = maestros(glpi, tickets)
        ids["usuarios"]["zabbix"] = next(x["id"] for x in glpi.todos("User") if x["name"] == "zabbix")
    finally:
        glpi.cerrar()
    log(f"{len(tickets)} tickets ({sum(t['clase'] == 'alarma' for t in tickets)} de alarmas, "
        f"{sum(not t['sla'] for t in tickets)} de terceros), {len(problemas)} problemas, {len(cambios)} cambios")
    sys.stdout.write(sql(tickets, problemas, cambios, ids))


if __name__ == "__main__":
    main()
