"""Motor de simulación del CSC Ibarra.

Cada TICK segundos calcula el estado de toda la red y lo envía a Zabbix por el
protocolo trapper. Las fallas se propagan como en la vida real:
corte de FDT → sus cámaras caen → la OLT pierde ONT → el VMS deja de grabar;
caída de un enlace del anillo → el tráfico se reenruta por el otro lado;
falla de energía → baterías se descargan → al agotarse caen router y OLT.

Escenarios: archivo escenarios.json (se relee en cada ciclo, no hay que reiniciar).
"""
import json
import math
import os
import random
import time
from datetime import datetime

import diagnostico
import inventario as inv
from zbx import send  # noqa

TICK = int(os.environ.get("TICK", "30"))
ESC_FILE = os.environ.get("ESCENARIOS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "escenarios.json"))
rnd = random.Random()

# Fallas que el modo automático puede disparar: (tipo, objetivos posibles, minutos min-max, peso).
# No incluye fallas que afectan el SLA (corte_fdt, app_caida, servidor_vms_caido…): esas se disparan a mano.
AUTO = [
    ("camara_caida", [c["id"] for c in inv.CAMARAS], (5, 25), 30),
    ("camara_sin_video", [c["id"] for c in inv.CAMARAS], (3, 15), 12),
    ("camara_sin_grabar", [c["id"] for c in inv.CAMARAS], (5, 20), 6),
    ("falla_switch_nodo", [c["sw"] for c in inv.CAMARAS], (5, 30), 5),
    ("falla_energia_nodo", [c["sw"] for c in inv.CAMARAS], (10, 45), 4),     # dying gasp en la ONT
    ("degradacion_optica", list(inv.FDTS) + sorted({c["fat"] for c in inv.CAMARAS}), (10, 40), 6),
    ("corte_fat", sorted({c["fat"] for c in inv.CAMARAS}), (8, 30), 5),
    ("corte_enlace", list(inv.ENLACES), (5, 15), 2),
    ("caida_isp", ["WAN-ISP-01", "WAN-ISP-02"], (5, 15), 2),
    ("falla_energia", ["SAI", "CAR", "CSC"], (10, 35), 2),
    ("ataque_firewall", ["FW-CSC-01"], (5, 12), 2),
    ("db_lenta", ["DB-INCIDENTES-01", "DB-VMS-01", "DB-LPR-01"], (5, 15), 3),
    ("replica_atrasada", ["DB-INCIDENTES-02"], (5, 15), 2),
    ("app_lenta", ["APP-CAD", "APP-PORTAL", "APP-API", "APP-GIS", "APP-VMS-WEB"], (5, 15), 3),
    ("temperatura_alta", ["AMB-DC-CSC"], (10, 25), 1),
    ("puerta_abierta", ["AMB-DC-CSC"], (2, 6), 2),
]


class Sim:
    def __init__(self, proxies=None):
        # Con proxies cada central recolecta localmente: un corte del anillo no deja sin datos al sitio
        self.proxies = (os.environ.get("LAB_PROXIES", "0") == "1") if proxies is None else proxies
        self.walk = {}
        self.batt = {"CSC": 100.0, "SAI": 100.0, "CAR": 100.0, "UPS": 100.0}
        self.fuel = 92.0
        self.gen_on = False
        self.auto_events = []          # [(tipo, objetivo, expira_ts)]
        self.disk = {"STG-NAS-01": 71.0}
        self.flaky = {}                # cámaras con microcortes
        self.last_ha_switch = False
        self.ont_causa = {}            # causa de la última caída de cada ONT: 2 dying gasp, 3 LOS, 4 LOF
        self.snap = {}                 # estado del último ciclo (lo usa el agente SNMP)

    # -------------------------------------------------- utilidades
    def rw(self, key, base, sigma, lo, hi, revert=0.15):
        """Caminata aleatoria con retorno a la media (valores realistas, sin saltos)."""
        v = self.walk.get(key, base)
        v = v + rnd.gauss(0, sigma) + (base - v) * revert
        v = max(lo, min(hi, v))
        self.walk[key] = v
        return v

    @staticmethod
    def hora_factor(ts=None):
        """Actividad según la hora: 0.6 de madrugada, ~1.0 a media tarde."""
        n = datetime.fromtimestamp(ts) if ts else datetime.now()
        h = n.hour + n.minute / 60
        return 0.6 + 0.4 * math.sin((h - 6) / 18 * math.pi) if 6 <= h <= 24 else 0.6

    def eventos(self, now):
        try:
            with open(ESC_FILE, encoding="utf-8") as f:
                esc = json.load(f)
        except Exception as e:
            esc = {"auto": True, "eventos": []}
            if os.path.exists(ESC_FILE):
                print(f"[sim] aviso: escenarios.json inválido ({e}); se usa modo automático", flush=True)
        manual = [(e.get("tipo"), e.get("objetivo"), e) for e in esc.get("eventos", []) if e.get("activo", True)]
        self.auto_events = [e for e in self.auto_events if e[2] > now]
        if esc.get("auto", True):
            intensidad = float(esc.get("intensidad", 1.0))
            if len(self.auto_events) < 4 and rnd.random() < 0.06 * intensidad * TICK / 30:
                tipo, objs, (a, b), _ = rnd.choices(AUTO, weights=[x[3] for x in AUTO])[0]
                obj = rnd.choice(objs)
                dur = rnd.uniform(a, b) * 60
                self.auto_events.append((tipo, obj, now + dur))
                print(f"[sim] falla automática: {tipo} → {obj} durante {dur / 60:.0f} min", flush=True)
        else:
            self.auto_events = []
        act = {}
        for tipo, obj, extra in manual + [(t, o, {}) for t, o, _ in self.auto_events]:
            act.setdefault(tipo, {})[obj] = extra or {}
        # cámaras con video RTSP real: si su flujo no está publicado en MediaMTX, la cámara está caída de verdad
        for cam in self.camaras_reales_caidas():
            act.setdefault("camara_caida", {})[cam] = {"real": True}
        return act

    def camaras_reales_caidas(self):
        api = os.environ.get("RTSP_API")
        if not api:
            return []
        try:
            import requests
            from plantillas_lab import CAMARAS_REALES
            items = requests.get(api + "/v3/paths/list", timeout=2).json().get("items", [])
            listos = {i["name"] for i in items if i.get("ready")}
            caidas = [c for c in CAMARAS_REALES if c not in listos]
            if caidas != getattr(self, "_ult_caidas", None):
                print(f"[sim] video real: {len(CAMARAS_REALES) - len(caidas)}/{len(CAMARAS_REALES)} flujos publicados"
                      + (f" · sin flujo: {', '.join(caidas)}" if caidas else ""), flush=True)
                self._ult_caidas = caidas
            return caidas
        except Exception:
            return []          # si MediaMTX no responde no se inventan caídas

    # -------------------------------------------------- ciclo
    def tick(self, now=None, ev=None, dt=None):
        """now/ev/dt se pasan en la carga histórica; en vivo se usan la hora actual y escenarios.json."""
        now = now or time.time()
        ev = self.eventos(now) if ev is None else ev
        dt = dt or TICK
        on = lambda tipo, obj: obj in ev.get(tipo, {})
        V = []

        def lat(obj, ms):
            """Latencia con la falla latencia_alta (ms extra) si está activa en ese equipo."""
            return ms + (float(ev["latencia_alta"][obj].get("ms", 120)) if on("latencia_alta", obj) else 0.0)

        def perd(obj, pct):
            """Pérdida con la falla perdida_paquetes (% extra) si está activa en ese equipo."""
            return min(100.0, pct + (float(ev["perdida_paquetes"][obj].get("pct", 30)) if on("perdida_paquetes", obj) else 0.0))

        def put(h, k, v):
            if isinstance(v, float):
                v = round(v, 3)
            V.append((h, k, v, now))

        dt_min = dt / 60

        # ---------------- energía
        site_up = {}
        csc_ac = not on("falla_energia", "CSC")
        gen_fail = on("falla_generador", "GEN-CSC-01") or on("falla_generador", "CSC")
        self.gen_on = (not csc_ac) and not gen_fail
        if self.gen_on:
            self.fuel = max(0.0, self.fuel - 0.12 * dt_min)
        else:
            self.fuel = min(92.0, self.fuel + 0.02 * dt_min)
        if self.fuel <= 0:
            self.gen_on = False
        ups_input = csc_ac or self.gen_on
        for sid, s in inv.SITIOS.items():
            ac = not on("falla_energia", sid)
            if sid == "CSC":
                ac = ups_input
            aut = 45.0
            self.batt[sid] = max(0.0, self.batt[sid] - 100 / aut * dt_min) if not ac else min(100.0, self.batt[sid] + 4 * dt_min)
            site_up[sid] = ac or self.batt[sid] > 0
            load = self.rw(f"{sid}.load", 38, 1.5, 20, 70)
            put(s["rect"], "csc.pwr.ac", int(ac))
            put(s["rect"], "csc.pwr.batt", self.batt[sid])
            put(s["rect"], "csc.pwr.runtime", aut * self.batt[sid] / 100 * (40 / load))
            put(s["rect"], "csc.pwr.load", load if site_up[sid] else 0.0)
            put(s["rect"], "csc.pwr.volt", (self.rw(f"{sid}.v", 54.2, 0.05, 53.6, 54.6) if ac else 44 + 8 * self.batt[sid] / 100) if site_up[sid] else 0.0)
        # UPS del centro de datos
        self.batt["UPS"] = self.batt["UPS"] - 100 / 25 * dt_min if not ups_input else min(100.0, self.batt["UPS"] + 5 * dt_min)
        self.batt["UPS"] = max(0.0, self.batt["UPS"])
        dc_up = ups_input or self.batt["UPS"] > 0
        ups_load = self.rw("ups.load", 52, 1.2, 35, 75)
        put("UPS-CSC-01", "csc.pwr.ac", int(csc_ac))
        put("UPS-CSC-01", "csc.pwr.batt", self.batt["UPS"])
        put("UPS-CSC-01", "csc.pwr.runtime", 25 * self.batt["UPS"] / 100 * (52 / ups_load))
        put("UPS-CSC-01", "csc.pwr.load", ups_load if dc_up else 0.0)
        put("UPS-CSC-01", "csc.pwr.volt", self.rw("ups.v", 220, 0.6, 216, 224) if dc_up else 0.0)
        put("GEN-CSC-01", "csc.gen.running", int(self.gen_on))
        put("GEN-CSC-01", "csc.gen.fuel", self.fuel)
        put("GEN-CSC-01", "csc.gen.fault", int(gen_fail and not csc_ac))
        site_up["CSC"] = site_up["CSC"] and dc_up

        # ---------------- routers y anillo
        rtr_up = {sid: site_up[sid] and not on("caida_router", s["router"]) for sid, s in inv.SITIOS.items()}
        lnk_up = {lid: rtr_up[e["a"]] and rtr_up[e["b"]] and not on("corte_enlace", lid) for lid, e in inv.ENLACES.items()}
        # alcanzabilidad desde el CSC
        reach = {"CSC": rtr_up["CSC"]}
        reach["SAI"] = rtr_up["SAI"] and reach["CSC"] and (lnk_up["ENL-E01"] or (lnk_up["ENL-E02"] and lnk_up["ENL-E03"])) \
            and not on("bucle_enrutamiento", "SAI")
        reach["CAR"] = rtr_up["CAR"] and reach["CSC"] and (lnk_up["ENL-E03"] or (lnk_up["ENL-E02"] and lnk_up["ENL-E01"])) \
            and not on("bucle_enrutamiento", "CAR")
        olt_up = {sid: site_up[sid] and not on("caida_olt", s["olt"]) for sid, s in inv.SITIOS.items()}
        olt_reach = {sid: olt_up[sid] and reach[sid] for sid in inv.SITIOS}
        # con proxy local los datos del sitio siguen llegando (al proxy) aunque el anillo esté cortado
        emite = {sid: olt_up[sid] and (reach[sid] or (self.proxies and rtr_up[sid])) for sid in inv.SITIOS}

        # ---------------- VMS / almacenamiento
        vms_up = {v: dc_up and not on("servidor_vms_caido", v) for v in inv.VMS_REC}
        nas_used = self.disk["STG-NAS-01"] = 97.5 if on("disco_lleno", "STG-NAS-01") else \
            self.rw("nas.used", 71.0, 0.02, 69.0, 74.0, revert=0.02)
        nas_full = nas_used >= 99

        # ---------------- cámaras
        cam_on, cam_rec, traffic_site, fdt_stats, olt_stats, vms_stats = {}, {}, {k: 0.0 for k in inv.SITIOS}, {}, {}, {}
        snap_cams = {}
        total_video = 0.0
        for c in inv.CAMARAS:
            cid = c["id"]
            fiber_cut = on("corte_fdt", c["fdt"]) or on("corte_fat", c["fat"])
            degr = 0.0
            for obj in (c["fdt"], c["fat"]):
                if on("degradacion_optica", obj):
                    degr = max(degr, float(ev["degradacion_optica"][obj].get("db", 7.0)))
            rx = self.rw(f"{cid}.rx", c["rx_base"] - degr, 0.05, -40, -8, revert=0.5)
            light = not fiber_cut and rx > -28.5 and olt_up[c["sitio"]]
            central = olt_reach[c["sitio"]]          # el video llega al CSC (VMS)
            # microcortes ocasionales (cámaras con margen óptico bajo fallan más)
            p = 0.0006 * (1.5 if c["margin_db"] < 5 else 1.0) * dt / 30
            if cid not in self.flaky and rnd.random() < p:
                self.flaky[cid] = now + rnd.uniform(1, 4) * 60
            if self.flaky.get(cid, 0) < now:
                self.flaky.pop(cid, None)
            # nodo: ONT → switch PoE → cámara
            sin_energia = on("falla_energia_nodo", c["sw"]) or on("falla_energia_nodo", cid)
            ont_up = light and emite[c["sitio"]] and not sin_energia
            if not ont_up and emite[c["sitio"]] and olt_up[c["sitio"]]:
                self.ont_causa[cid] = 2 if sin_energia else 3 if (fiber_cut or rx <= -38) else 4 if rx <= -28.5 else 3
            sw_up = ont_up and not on("falla_switch_nodo", c["sw"])
            cam_hw = not on("camara_caida", cid)
            online = sw_up and cam_hw and cid not in self.flaky
            if emite[c["sitio"]]:
                put(c["ont_host"], "csc.ont.status", int(ont_up))
                if ont_up:
                    put(c["ont_host"], "csc.ont.rx", rx)
                    put(c["ont_host"], "csc.ont.tx", self.rw(f"{cid}.otx", 2.3, 0.03, 0.5, 5, revert=0.5))
                    put(c["ont_host"], "csc.ont.temp", self.rw(f"{cid}.ot", 47, 0.3, 20, 85))
            put(c["sw"], "csc.poe.up", int(sw_up))
            if sw_up:
                put(c["sw"], "csc.poe.cam_link", int(cam_hw))
                put(c["sw"], "csc.poe.power", self.rw(f"{cid}.pw", (31 if "PTZ" in c["tipo"] else 9) + 4, 0.4, 0, 90) if cam_hw else 4.0)
                put(c["sw"], "csc.poe.temp", self.rw(f"{cid}.st", 39 + 6 * self.hora_factor(now), 0.4, 10, 85))
            video = online and not on("camara_sin_video", cid)
            rec = video and central and vms_up[c["vms"]] and not on("camara_sin_grabar", cid) and not nas_full
            cam_on[cid], cam_rec[cid] = online, rec
            put(cid, "csc.cam.online", int(online))
            # La OLT reporta la potencia aunque la cámara no responda (si la OLT es gestionable)
            if emite[c["sitio"]]:
                put(cid, "csc.ont.rx", rx if ont_up else -40.0)
            snap_cams[cid] = {"ont_up": ont_up, "rx": rx if ont_up else -40.0, "online": online,
                              "br": 0.0, "causa": self.ont_causa.get(cid, 1)}
            if online:
                base_lat = 3.0 if c["ambito"] == "Urbano" else 6.0
                put(cid, "csc.cam.latency", lat(cid, self.rw(f"{cid}.lat", base_lat, 0.4, 0.8, 60)))
                lossv = self.rw(f"{cid}.loss", 0.05 + (2.0 if degr >= 6 else 0.0), 0.05, 0, 30, revert=0.4)
                put(cid, "csc.cam.loss", perd(cid, lossv))
                put(cid, "csc.cam.temp", self.rw(f"{cid}.t", 41, 0.3, 25, 70))
            else:
                put(cid, "csc.cam.loss", 100.0)
            put(cid, "csc.cam.video", int(video))
            br = self.rw(f"{cid}.br", c["mbps"] * 1e6, c["mbps"] * 4e4, c["mbps"] * 5e5, c["mbps"] * 1.6e6) if video else 0.0
            put(cid, "csc.cam.bitrate", br)
            put(cid, "csc.cam.fps", self.rw(f"{cid}.fps", 25 if "PTZ" not in c["tipo"] else 30, 0.3, 5, 30, revert=0.5) if video else 0.0)
            put(cid, "csc.cam.rec", int(rec))
            snap_cams[cid]["br"] = br
            if video and central:
                traffic_site[c["sitio"]] += br
                total_video += br
            f = fdt_stats.setdefault(c["fdt"], [0, 0, []])
            f[1] += 1
            if online:
                f[0] += 1
                f[2].append(rx)
            o = olt_stats.setdefault(c["olt"], [0, 0])
            o[1] += 1
            o[0] += int(online)
            vs = vms_stats.setdefault(c["vms"], [0, 0, 0.0])
            vs[0] += 1
            vs[1] += int(rec)
            vs[2] += br if rec else 0.0

        for fid, (onl, tot, rxs) in fdt_stats.items():
            put(fid, "csc.fdt.cams_online", onl)
            put(fid, "csc.fdt.cams_total", tot)
            if rxs:
                put(fid, "csc.fdt.rx_avg", sum(rxs) / len(rxs))

        # ---------------- OLT
        for sid, s in inv.SITIOS.items():
            olt = s["olt"]
            put(olt, "csc.olt.up", int(emite[sid]))
            if not emite[sid]:
                continue
            onl, tot = olt_stats[olt]
            fdts = [f for f, (o, _, _) in inv.FDTS.items() if o == olt]
            pon = sum(4 for f in fdts if not on("corte_fdt", f))
            put(olt, "csc.olt.cpu", self.rw(f"{olt}.cpu", 22, 1.5, 5, 95))
            put(olt, "csc.olt.temp", self.rw(f"{olt}.t", 42 if sid != "CSC" else 38, 0.3, 25, 80) + (6 if on("falla_energia", sid) else 0))
            put(olt, "csc.olt.pon_up", pon)
            put(olt, "csc.olt.onts_online", onl)
            put(olt, "csc.olt.onts_total", tot)
            put(olt, "csc.olt.uplink_util", traffic_site[sid] / 10e9 * 100)

        # ---------------- anillo IP/MPLS: reenrutamiento
        mgmt = 25e6
        carga = {lid: 0.0 for lid in inv.ENLACES}
        t_sai = traffic_site["SAI"] + mgmt if reach["SAI"] else 0.0
        t_car = traffic_site["CAR"] + mgmt if reach["CAR"] else 0.0
        if reach["SAI"]:
            if lnk_up["ENL-E01"]:
                carga["ENL-E01"] += t_sai
            else:
                carga["ENL-E02"] += t_sai
                carga["ENL-E03"] += t_sai
        if reach["CAR"]:
            if lnk_up["ENL-E03"]:
                carga["ENL-E03"] += t_car
            else:
                carga["ENL-E02"] += t_car
                carga["ENL-E01"] += t_car
        for lid, e in inv.ENLACES.items():
            up = lnk_up[lid]
            put(lid, "csc.lnk.status", int(up))
            if not up:
                put(lid, "csc.lnk.in", 0.0)
                put(lid, "csc.lnk.out", 0.0)
                put(lid, "csc.lnk.util", 0.0)
                continue
            in_bps = carga[lid] * self.rw(f"{lid}.j", 1.0, 0.01, 0.95, 1.05) + 2e6
            out_bps = in_bps * 0.04 + 3e6
            put(lid, "csc.lnk.in", in_bps)
            put(lid, "csc.lnk.out", out_bps)
            put(lid, "csc.lnk.util", max(in_bps, out_bps) / 10e9 * 100)
            put(lid, "csc.lnk.latency", lat(lid, self.rw(f"{lid}.lat", e["lat_ms"], 0.05, 0.3, 50)))
            put(lid, "csc.lnk.loss", perd(lid, self.rw(f"{lid}.loss", 0.0, 0.003, 0, 5, revert=0.5)))

        for sid, s in inv.SITIOS.items():
            r = s["router"]
            visible = rtr_up[sid] and (reach[sid] or self.proxies)
            put(r, "csc.rtr.up", int(visible))
            if not visible:
                continue
            adj = sum(1 for lid, e in inv.ENLACES.items() if lnk_up[lid] and sid in (e["a"], e["b"]))
            thru = sum(carga[lid] for lid, e in inv.ENLACES.items() if sid in (e["a"], e["b"])) + traffic_site[sid]
            put(r, "csc.rtr.adj", adj)
            put(r, "csc.rtr.cpu", self.rw(f"{r}.cpu", 18 + thru / 1e9 * 3, 1.2, 3, 99))
            put(r, "csc.rtr.mem", self.rw(f"{r}.mem", 41, 0.2, 20, 95, revert=0.05))
            put(r, "csc.rtr.temp", self.rw(f"{r}.t", 44, 0.3, 25, 80))
            put(r, "csc.rtr.thru", thru)

        # ---------------- interconexión 100G con el SIS ECU 911 Ibarra
        e = inv.ECU911
        ecu_lnk = rtr_up["CSC"] and reach["CSC"] and dc_up and not on("corte_enlace", e["enlace"])
        ecu_up = ecu_lnk and not on("caida_ecu911", e["host"])
        compartidas = [c for c in inv.CAMARAS[::max(1, len(inv.CAMARAS) // e["camaras_compartidas"])]][:e["camaras_compartidas"]]
        streams = sum(1 for c in compartidas if cam_on.get(c["id"]))
        put(e["enlace"], "csc.lnk.status", int(ecu_lnk))
        if ecu_lnk:
            v_out = sum(c["mbps"] * 1e6 for c in compartidas if cam_on.get(c["id"])) * self.rw("ecu.j", 1.0, 0.01, 0.95, 1.05) + 18e6
            v_in = self.rw("ecu.in", 35e6, 2e6, 5e6, 400e6)
            put(e["enlace"], "csc.lnk.out", v_out)
            put(e["enlace"], "csc.lnk.in", v_in)
            put(e["enlace"], "csc.lnk.util", max(v_in, v_out) / (e["cap_gbps"] * 1e9) * 100)
            put(e["enlace"], "csc.lnk.latency", lat(e["enlace"], self.rw("ecu.lat", e["lat_ms"], 0.03, 0.2, 30)))
            put(e["enlace"], "csc.lnk.loss", perd(e["enlace"], self.rw("ecu.loss", 0.0, 0.002, 0, 5, revert=0.5)))
        else:
            for k in ("csc.lnk.in", "csc.lnk.out", "csc.lnk.util"):
                put(e["enlace"], k, 0.0)
        put(e["host"], "csc.ext.up", int(ecu_up))
        if ecu_up:
            put(e["host"], "csc.ext.latency", lat(e["enlace"], self.rw("ecu.lat2", 0.9, 0.05, 0.3, 50)))
            put(e["host"], "csc.ext.streams", streams)
            put(e["host"], "csc.ext.api", int(not on("integracion_ecu911_caida", e["host"])))
            put(e["host"], "csc.ext.events", int(self.rw("ecu.ev", 120 * self.hora_factor(now), 6, 0, 2000, revert=0.3)))

        # ---------------- núcleo del CSC
        hf = self.hora_factor(now)
        isp1 = dc_up and not on("caida_isp", "WAN-ISP-01")
        isp2 = dc_up and not on("caida_isp", "WAN-ISP-02")
        internet = self.rw("inet", 260e6 * hf, 8e6, 40e6, 900e6)
        for h, up, cap, share in (("WAN-ISP-01", isp1, 1000e6, 1.0 if isp1 else 0.0),
                                  ("WAN-ISP-02", isp2, 500e6, 0.0 if isp1 else (1.0 if isp2 else 0.0))):
            put(h, "csc.wan.status", int(up))
            if not up:
                continue
            down = internet * share + self.rw(f"{h}.base", 6e6, 5e5, 1e6, 2e7)
            upl = down * 0.35
            put(h, "csc.wan.in", down)
            put(h, "csc.wan.out", upl)
            put(h, "csc.wan.util", max(down, upl) / cap * 100)
            put(h, "csc.wan.latency", lat(h, self.rw(f"{h}.lat", 18 if h.endswith("01") else 32, 1.0, 5, 400)))
            put(h, "csc.wan.loss", perd(h, self.rw(f"{h}.loss", 0.05, 0.03, 0, 10, revert=0.4)))

        ataque = on("ataque_firewall", "FW-CSC-01") or on("ataque_firewall", "FW-CSC-02")
        fw1_up = dc_up and not on("caida_firewall", "FW-CSC-01")
        fw2_up = dc_up and not on("caida_firewall", "FW-CSC-02")
        activo = "FW-CSC-01" if fw1_up else "FW-CSC-02"
        for h, up in (("FW-CSC-01", fw1_up), ("FW-CSC-02", fw2_up)):
            put(h, "csc.fw.up", int(up))
            if not up:
                continue
            es_act = h == activo
            put(h, "csc.fw.ha_role", int(es_act))
            sess = self.rw(f"{h}.sess", (380000 if ataque else 24000 * hf) if es_act else 300, 1500, 0, 900000, revert=0.6)
            put(h, "csc.fw.sessions", int(sess))
            put(h, "csc.fw.cpu", self.rw(f"{h}.cpu", (91 if ataque else 28) if es_act else 4, 1.5, 1, 100, revert=0.5))
            put(h, "csc.fw.mem", self.rw(f"{h}.mem", 46 if es_act else 31, 0.3, 10, 99))
            put(h, "csc.fw.thru", (internet + 40e6) if es_act else 1e5)
            put(h, "csc.fw.vpn_up", (6 - (2 if (isp1 is False and isp2 is False) else 0)) if es_act else 0)
            put(h, "csc.fw.threats", int(self.rw(f"{h}.thr", (2400 if ataque else 35 * hf) if es_act else 0, 8, 0, 9000, revert=0.6)))

        sw = {"SW-CORE-01": (48, total_video * 0.55 + internet * 0.5), "SW-CORE-02": (48, total_video * 0.45 + internet * 0.5),
              "SW-DC-01": (48, total_video * 1.1), "SW-SALA-01": (24, 900e6 * hf)}
        for h, (ports, thru) in sw.items():
            put(h, "csc.sw.up", int(dc_up))
            if not dc_up:
                continue
            put(h, "csc.sw.cpu", self.rw(f"{h}.cpu", 14, 1, 2, 95))
            put(h, "csc.sw.temp", self.rw(f"{h}.t", 38, 0.3, 20, 80) + (12 if on("temperatura_alta", "AMB-DC-CSC") else 0))
            put(h, "csc.sw.ports_up", ports - (2 if h.startswith("SW-CORE") else 3))
            put(h, "csc.sw.errors", int(self.rw(f"{h}.err", 2, 1, 0, 500, revert=0.5)))
            put(h, "csc.sw.thru", thru)

        servidores = {"SRV-VMS-MGMT": 30, "SRV-LPR-01": 64, "SRV-VIDEOWALL": 42, "SRV-AD-01": 12, "SRV-BACKUP-01": 20,
                      inv.GESTOR_OLT: 26}
        servidores.update({v: 48 for v in inv.VMS_REC})
        for h, cpu in servidores.items():
            up = dc_up and not on("servidor_caido", h) and not (h in inv.VMS_REC and on("servidor_vms_caido", h))
            put(h, "csc.srv.up", int(up))
            if not up:
                continue
            put(h, "csc.srv.cpu", self.rw(f"{h}.cpu", cpu * (0.8 + 0.4 * hf), 2, 1, 100))
            put(h, "csc.srv.mem", self.rw(f"{h}.mem", 62, 0.4, 20, 99, revert=0.05))
            put(h, "csc.srv.disk", 95.5 if on("disco_lleno", h) else self.rw(f"{h}.disk", 48, 0.02, 30, 80, revert=0.01))
            put(h, "csc.srv.load", self.rw(f"{h}.load", cpu / 12, 0.2, 0.1, 40))
        for v in inv.VMS_REC:
            a, r_, ing = vms_stats.get(v, [0, 0, 0.0])
            put(v, "csc.vms.service", int(vms_up[v]))
            put(v, "csc.vms.assigned", a)
            put(v, "csc.vms.recording", r_ if vms_up[v] else 0)
            put(v, "csc.vms.ingest", ing if vms_up[v] else 0.0)

        put("STG-NAS-01", "csc.stg.up", int(dc_up))
        if dc_up:
            put("STG-NAS-01", "csc.stg.used", nas_used)
            # 480 TB, video ≈ total_video bps → días de retención
            libre_tb = 480 * (1 - nas_used / 100)
            put("STG-NAS-01", "csc.stg.retention", 34.0 if not on("disco_lleno", "STG-NAS-01") else max(0.5, libre_tb * 8e12 / max(total_video, 1) / 86400))
            put("STG-NAS-01", "csc.stg.write", total_video)
            put("STG-NAS-01", "csc.stg.disks_failed", 1 if on("falla_disco", "STG-NAS-01") else 0)

        dbs = {"DB-INCIDENTES-01": (140, 320), "DB-INCIDENTES-02": (40, 60), "DB-VMS-01": (90, 850), "DB-LPR-01": (60, 1400)}
        db_up = {}
        for h, (conn, tps) in dbs.items():
            up = dc_up and not on("db_caida", h)
            db_up[h] = up
            put(h, "csc.db.up", int(up))
            if not up:
                continue
            lenta = on("db_lenta", h)
            put(h, "csc.db.conn", int(self.rw(f"{h}.conn", conn * (1.6 if lenta else 1) * (0.7 + 0.3 * hf), 4, 1, 600)))
            put(h, "csc.db.tps", self.rw(f"{h}.tps", tps * hf * (0.6 if lenta else 1), tps * 0.03, 0, tps * 4))
            put(h, "csc.db.slow", int(self.rw(f"{h}.slow", 28 if lenta else 1, 1, 0, 300, revert=0.5)))
            lag = 0.0
            if h == "DB-INCIDENTES-02":
                lag = 180.0 if on("replica_atrasada", h) or not db_up.get("DB-INCIDENTES-01", True) else self.rw("lag", 0.4, 0.2, 0, 10, revert=0.5)
            put(h, "csc.db.lag", lag)
            put(h, "csc.db.disk", self.rw(f"{h}.disk", 58, 0.02, 30, 99, revert=0.01))

        incidentes = int(self.rw("incid", 38 * hf, 2, 3, 150, revert=0.1))
        apps = {"APP-CAD": (180, 900, 16), "APP-PORTAL": (260, 3200, 2400), "APP-API": (90, 6000, 0),
                "APP-GIS": (220, 700, 20), "APP-NOTIF": (120, 400, 0), "APP-VMS-WEB": (300, 500, 14)}
        for h, (resp, rpm, users) in apps.items():
            extra = dict(inv.CSC_CORE_IDX[h])
            dep_ok = extra.get("db") is None or db_up.get(extra["db"], True)
            up = dc_up and dep_ok and not on("app_caida", h)
            put(h, "csc.app.up", int(up))
            if not up:
                put(h, "csc.app.queue", int(self.rw(f"{h}.q", 900, 30, 0, 5000, revert=0.2)) if h == "APP-NOTIF" else 0)
                continue
            lenta = on("app_lenta", h) or (extra.get("db") and on("db_lenta", extra["db"]))
            put(h, "csc.app.resp", self.rw(f"{h}.resp", resp * (14 if lenta else 1), resp * 0.06, 20, 30000, revert=0.5))
            put(h, "csc.app.rpm", int(self.rw(f"{h}.rpm", rpm * hf, rpm * 0.03, 0, rpm * 5)))
            put(h, "csc.app.err", self.rw(f"{h}.err", 7.5 if lenta else 0.3, 0.15, 0, 100, revert=0.5))
            put(h, "csc.app.users", int(self.rw(f"{h}.u", users * hf, max(1, users * 0.03), 0, users * 3 + 1)))
            q = incidentes if h == "APP-CAD" else int(self.rw(f"{h}.q", 12, 3, 0, 5000, revert=0.4))
            put(h, "csc.app.queue", q)

        put("AMB-DC-CSC", "csc.env.temp", self.rw("amb.t", 31.5 if on("temperatura_alta", "AMB-DC-CSC") or not dc_up else 22.0, 0.15, 15, 45, revert=0.2))
        put("AMB-DC-CSC", "csc.env.hum", self.rw("amb.h", 45, 0.4, 20, 90, revert=0.05))
        put("AMB-DC-CSC", "csc.env.door", int(on("puerta_abierta", "AMB-DC-CSC")))

        # ---------------- KPI
        n_on = sum(cam_on.values())
        put("CSC-KPI", "csc.kpi.cams_total", len(inv.CAMARAS))
        put("CSC-KPI", "csc.kpi.cams_online", n_on)
        put("CSC-KPI", "csc.kpi.cams_rec", sum(cam_rec.values()))
        put("CSC-KPI", "csc.kpi.avail", n_on / len(inv.CAMARAS) * 100)
        put("CSC-KPI", "csc.kpi.video_total", total_video)
        put("CSC-KPI", "csc.kpi.incidents", incidentes)
        put("CSC-KPI", "csc.kpi.events", sum(len(v) for v in ev.values()))
        self.snap = {"now": now, "dt": dt, "rtr_up": rtr_up, "reach": reach, "emite": emite, "olt_up": olt_up,
                     "lnk_up": lnk_up, "carga": carga, "traffic_site": traffic_site, "dc_up": dc_up,
                     "cams": snap_cams, "ecu": (ecu_lnk, locals().get("v_in", 0.0), locals().get("v_out", 0.0)),
                     "sw_thru": {h: t for h, (_, t) in sw.items()}, "internet": internet,
                     "corte_fdt": {f for f in inv.FDTS if on("corte_fdt", f)}}
        return V, ev, n_on


_DESTINO = {h["host"]: inv.PROXIES.get(h["sitio"]) for h in inv.hosts()}


def enrutar(V, proxies, server):
    """Agrupa los valores por destino: proxy de la central o servidor (nodos HA)."""
    out = {}
    for v in V:
        d = (_DESTINO.get(v[0]) if proxies else None) or server
        out.setdefault(d, []).append(v)
    return out


def run(server, port, dry=False, ciclos=None):
    sim = Sim()
    diag = None if dry else diagnostico.Servicio()     # ping y traceroute simulados
    n = 0
    red = None
    if os.environ.get("SNMP_AGENTE", "0") == "1":
        import snmpred
        red = snmpred.iniciar(log=lambda m: print(m, flush=True))
    print(f"[sim] iniciando: tick {TICK}s → {server}:{port} · escenarios en {ESC_FILE}", flush=True)
    while ciclos is None or n < ciclos:
        t0 = time.time()
        V, ev, n_on = sim.tick()
        if diag:
            diag.actualizar(V, ev)
        if red:
            try:
                red.actualizar(sim.snap)
            except Exception as e:
                print(f"[snmp] no se pudo actualizar la MIB: {e}", flush=True)
        if dry:
            ok, fail = len(V), 0
        else:
            ok = fail = 0
            for destino, vals in enrutar(V, sim.proxies, server).items():
                try:
                    o, f_ = send(destino, port, vals)
                except OSError as e:
                    o, f_ = 0, len(vals)
                    print(f"[sim] no se pudo enviar a {destino}: {e}", flush=True)
                ok += o
                fail += f_
        activos = ", ".join(f"{t}:{','.join(o)}" for t, o in ev.items()) or "ninguna"
        print(f"[sim] {datetime.now():%H:%M:%S} valores {ok} ok / {fail} rechazados · cámaras en línea {n_on}/145 · fallas: {activos}", flush=True)
        if fail and n < 6:
            import zbx
            print(f"[sim] respuesta del servidor: {zbx.ULTIMA_RESPUESTA}", flush=True)
        n += 1
        if ciclos is None or n < ciclos:
            time.sleep(max(1, TICK - (time.time() - t0)))
