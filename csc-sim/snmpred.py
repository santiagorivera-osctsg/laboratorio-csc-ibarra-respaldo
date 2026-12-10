"""Construye la MIB de cada equipo emulado (routers, OLT, switches núcleo) a partir del estado del simulador."""
import random

import inventario as inv
import snmpagent as sa

# equipo → puerto UDP del agente emulado (los proxies/servidor consultan csc-sim:<puerto>)
EQUIPOS = {"RTR-CSC-01": 16101, "RTR-SAI-01": 16102, "RTR-CAR-01": 16103,
           "OLT-001": 16111, "OLT-002": 16112, "OLT-003": 16113,
           "SW-CORE-01": 16121, "SW-CORE-02": 16122}

GPON_TYPE, ETH_TYPE = 250, 6
CAMS_OLT = {s["olt"]: [c for c in inv.CAMARAS if c["olt"] == s["olt"]] for s in inv.SITIOS.values()}
FDT_OLT = {s["olt"]: [f for f, (o, _, _) in inv.FDTS.items() if o == s["olt"]] for s in inv.SITIOS.values()}


def pon_de(fdt_idx, entrada):
    k = fdt_idx * 4 + entrada            # mismo orden que el ODF de FibraPlan: FDT-001 entrada 1 = pon1/1
    return f"pon{k // 16 + 1}/{k % 16 + 1}"


class RedSNMP:
    def __init__(self, agente):
        self.ag = agente
        self.oct = {}
        r = random.Random(7)
        self.boot = {e: None for e in EQUIPOS}
        self.boot_ini = {e: r.uniform(9, 60) * 86400 for e in EQUIPOS}   # equipos encendidos hace 9–60 días
        self.prev_power = {e: True for e in EQUIPOS}

    def _ctr(self, dev, ifn, bps_in, bps_out, dt):
        c = self.oct.setdefault((dev, ifn), [random.randint(10 ** 9, 10 ** 12), random.randint(10 ** 9, 10 ** 12)])
        c[0] += int(max(0.0, bps_in) * dt / 8)
        c[1] += int(max(0.0, bps_out) * dt / 8)
        return c

    def _iface(self, dev, nombre, alias, tipo, mbps, up, bps_in, bps_out, dt, err=0):
        c = self._ctr(dev, nombre, bps_in if up else 0, bps_out if up else 0, dt)
        return {"nombre": nombre, "alias": alias, "tipo": tipo, "mbps": mbps, "oper": 1 if up else 2,
                "in_oct": c[0], "out_oct": c[1], "err": err}

    def _uptime(self, dev, powered, now):
        if self.boot[dev] is None:
            self.boot[dev] = now - self.boot_ini[dev]
        if powered and not self.prev_power[dev]:
            self.boot[dev] = now                  # volvió la energía: reinicio
        self.prev_power[dev] = powered
        return int((now - self.boot[dev]) * 100)

    def actualizar(self, s):
        if not s:
            return
        now, dt = s["now"], s["dt"]
        lnk, carga, ts = s["lnk_up"], s["carga"], s["traffic_site"]
        for sid, sit in inv.SITIOS.items():
            # ---------------- router
            r = sit["router"]
            vis = s["rtr_up"][sid] and (s["reach"][sid] or True)   # con proxy local siempre se consulta en el sitio
            up_t = self._uptime(r, s["rtr_up"][sid], now)
            ifs = [self._iface(r, "te1", f"Uplink {sit['olt']} (1)", ETH_TYPE, 10000, s["olt_up"][sid], ts[sid] / 2, 3e6, dt),
                   self._iface(r, "te2", f"Uplink {sit['olt']} (2)", ETH_TYPE, 10000, s["olt_up"][sid], ts[sid] / 2, 3e6, dt)]
            ring = {"CSC": [("te3", "ENL-E01", "E01 hacia RTR-SAI-01"), ("te4", "ENL-E03", "E03 hacia RTR-CAR-01")],
                    "SAI": [("te3", "ENL-E01", "E01 hacia RTR-CSC-01"), ("te4", "ENL-E02", "E02 hacia RTR-CAR-01")],
                    "CAR": [("te3", "ENL-E02", "E02 hacia RTR-SAI-01"), ("te4", "ENL-E03", "E03 hacia RTR-CSC-01")]}[sid]
            for ifn, l, alias in ring:
                c = carga.get(l, 0.0)
                if sid == "CSC":
                    i_, o_ = c, c * 0.04
                elif l == "ENL-E02":
                    i_, o_ = c / 2, c / 2
                else:
                    i_, o_ = c * 0.04, c
                ifs.append(self._iface(r, ifn, alias, ETH_TYPE, 10000, lnk.get(l, False), i_ + 2e6, o_ + 2e6, dt))
            if sid == "CSC":
                thru = s["sw_thru"]
                ifs.append(self._iface(r, "te5", "Core SW-CORE-01", ETH_TYPE, 10000, s["dc_up"], thru.get("SW-CORE-01", 0) * 0.2, thru.get("SW-CORE-01", 0) * 0.3, dt))
                ifs.append(self._iface(r, "te6", "Core SW-CORE-02", ETH_TYPE, 10000, s["dc_up"], thru.get("SW-CORE-02", 0) * 0.2, thru.get("SW-CORE-02", 0) * 0.3, dt))
                ecu_up, e_in, e_out = s["ecu"]
                ifs.append(self._iface(r, "hu1", "100G hacia SIS ECU 911 Ibarra", ETH_TYPE, 100000, ecu_up, e_in, e_out, dt))
            m = sa.mib_sistema(r, "Nokia 7250 IXR-e · SR OS 24 (emulado CSC Ibarra)", sit["nombre"], up_t, (1, 1))
            m.update(sa.mib_interfaces(ifs))
            self.ag.eq[r].actualizar(m, vis)

            # ---------------- OLT
            o = sit["olt"]
            vis_o = s["emite"][sid]
            up_o = self._uptime(o, s["olt_up"][sid], now)
            ifs = [self._iface(o, "uplink1", f"Hacia {r} te1", ETH_TYPE, 10000, s["olt_up"][sid], 2e6, ts[sid] / 2, dt),
                   self._iface(o, "uplink2", f"Hacia {r} te2", ETH_TYPE, 10000, s["olt_up"][sid], 2e6, ts[sid] / 2, dt)]
            onts = []
            fdts = FDT_OLT[o]
            for fi, f in enumerate(fdts):
                cams = [c for c in CAMS_OLT[o] if c["fdt"] == f]
                for e in range(4):
                    sub = [c for j, c in enumerate(cams) if j % 4 == e]
                    bps = sum(s["cams"].get(c["id"], {}).get("br", 0.0) for c in sub)
                    ifs.append(self._iface(o, pon_de(fi, e), f"{f} · entrada {e + 1}", GPON_TYPE, 2488,
                                           f not in s["corte_fdt"], bps * 0.02, bps, dt))
            for c in CAMS_OLT[o]:
                st = s["cams"].get(c["id"], {})
                fi = fdts.index(c["fdt"])
                j = [x["id"] for x in CAMS_OLT[o] if x["fdt"] == c["fdt"]].index(c["id"])
                onts.append({"serie": "CSCS%08X" % int(c["ont"][4:]), "camara": c["id"], "pon": pon_de(fi, j % 4),
                             "estado": 1 if st.get("ont_up") else 2, "rx_cdbm": int(round(st.get("rx", -40.0) * 100)),
                             "tx_cdbm": 230 if st.get("ont_up") else -4000, "causa": st.get("causa", 1),
                             "distancia": int(max(0.4, (c["loss_db"] - 19.2) / 0.35) * 1000)})
            m = sa.mib_sistema(o, "Nokia Lightspan MF-2 · OLT GPON (emulada CSC Ibarra)", sit["nombre"], up_o, (2, 1))
            m.update(sa.mib_interfaces(ifs))
            m.update(sa.mib_onts(onts))
            self.ag.eq[o].actualizar(m, vis_o)

        # ---------------- switches núcleo del CSC
        for sw in ("SW-CORE-01", "SW-CORE-02"):
            thru = s["sw_thru"].get(sw, 0.0)
            up_s = self._uptime(sw, s["dc_up"], now)
            otro = "SW-CORE-02" if sw.endswith("01") else "SW-CORE-01"
            fw = "FW-CSC-01" if sw.endswith("01") else "FW-CSC-02"
            spec = [("Eth1/1", f"Hacia {fw}", s["internet"] * 0.5, s["internet"] * 0.2),
                    ("Eth1/2", "Hacia RTR-CSC-01", thru * 0.3, thru * 0.2),
                    ("Eth1/3", "Hacia SW-DC-01", thru * 0.2, thru * 0.45),
                    ("Eth1/4", "Hacia SW-SALA-01" if sw.endswith("02") else "Reserva", thru * 0.05 if sw.endswith("02") else 0, thru * 0.1 if sw.endswith("02") else 0),
                    ("Eth1/49", f"Peer-link {otro} (1)", thru * 0.05, thru * 0.05),
                    ("Eth1/50", f"Peer-link {otro} (2)", thru * 0.05, thru * 0.05)]
            ifs = [self._iface(sw, n, a, ETH_TYPE, 40000 if n.startswith("Eth1/4") and len(n) > 6 else 10000,
                               s["dc_up"] and not (a == "Reserva"), i_, o_, dt) for n, a, i_, o_ in spec]
            m = sa.mib_sistema(sw, "Switch núcleo 48×10G (emulado CSC Ibarra)", "CSC Ibarra · centro de datos", up_s, (3, 1))
            m.update(sa.mib_interfaces(ifs))
            self.ag.eq[sw].actualizar(m, s["dc_up"])


def iniciar(log=print):
    ag = sa.Agente(EQUIPOS, log=log)
    ag.iniciar()
    return RedSNMP(ag)
