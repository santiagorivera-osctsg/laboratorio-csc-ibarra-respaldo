"""Agente SNMP v2c emulado (sin dependencias): un puerto UDP por equipo, MIB construida en vivo
desde el estado del simulador.

MIB servida por cada equipo:
  SNMPv2-MIB  system   (sysDescr, sysObjectID, sysUpTime, sysContact, sysName, sysLocation)
  IF-MIB      ifTable / ifXTable  (estado, velocidad, contadores de 64 bits que crecen con el tráfico simulado)
  CSC-ONT-MIB (empresa ficticia 99999, solo en las OLT): tabla de ONT con serie, cámara, puerto PON,
              estado, potencia Rx/Tx (centésimas de dBm), causa de la última caída y distancia.

Un equipo "caído" (sin energía o aislado sin proxy) no responde: Zabbix ve el timeout, como en la vida real.
"""
import bisect
import unicodedata
import select
import socket
import threading
import time

ENTERPRISE = (1, 3, 6, 1, 4, 1, 99999)
ONT_TABLE = ENTERPRISE + (1, 1, 1)
SYS = (1, 3, 6, 1, 2, 1, 1)
IF_NUMBER = (1, 3, 6, 1, 2, 1, 2, 1, 0)
IF_TABLE = (1, 3, 6, 1, 2, 1, 2, 2, 1)
IFX_TABLE = (1, 3, 6, 1, 2, 1, 31, 1, 1, 1)

# tipos BER / SNMP
INTEGER, OCTET, NULL, OID, SEQ = 0x02, 0x04, 0x05, 0x06, 0x30
COUNTER32, GAUGE32, TIMETICKS, COUNTER64 = 0x41, 0x42, 0x43, 0x46
NO_SUCH_OBJECT, NO_SUCH_INSTANCE, END_OF_MIB = 0x80, 0x81, 0x82
GET, GETNEXT, RESPONSE, SET, GETBULK = 0xA0, 0xA1, 0xA2, 0xA3, 0xA5


# ------------------------------------------------------------------ BER
def _len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def tlv(tag, content):
    return bytes([tag]) + _len(len(content)) + content


def enc_int(v, tag=INTEGER):
    v = int(v)
    n = max(1, (v.bit_length() + 8) // 8)
    return tlv(tag, v.to_bytes(n, "big", signed=True))


def enc_uint(v, tag, bits):
    v = int(v) % (1 << bits)
    b = v.to_bytes(max(1, (v.bit_length() + 7) // 8), "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return tlv(tag, b)


def enc_oid(oid):
    out = bytearray([oid[0] * 40 + oid[1]])
    for x in oid[2:]:
        part = [x & 0x7F]
        x >>= 7
        while x:
            part.append(0x80 | (x & 0x7F))
            x >>= 7
        out += bytes(reversed(part))
    return tlv(OID, bytes(out))


def enc_value(tag, v):
    if tag == INTEGER:
        return enc_int(v)
    if tag == OCTET:
        if isinstance(v, str):     # ASCII puro: las herramientas SNMP muestran UTF-8 como hexadecimal
            v = unicodedata.normalize("NFKD", v.replace("·", "-").replace("–", "-")).encode("ascii", "ignore")
        return tlv(OCTET, bytes(v))
    if tag == OID:
        return enc_oid(v)
    if tag in (COUNTER32, GAUGE32, TIMETICKS):
        return enc_uint(v, tag, 32)
    if tag == COUNTER64:
        return enc_uint(v, tag, 64)
    return tlv(tag, b"")


def dec(buf, i=0):
    tag = buf[i]
    ln = buf[i + 1]
    i += 2
    if ln & 0x80:
        k = ln & 0x7F
        ln = int.from_bytes(buf[i:i + k], "big")
        i += k
    return tag, buf[i:i + ln], i + ln


def dec_int(b):
    return int.from_bytes(b, "big", signed=True)


def dec_oid(b):
    oid = [b[0] // 40, b[0] % 40]
    x = 0
    for c in b[1:]:
        x = (x << 7) | (c & 0x7F)
        if not c & 0x80:
            oid.append(x)
            x = 0
    return tuple(oid)


def dec_seq(b):
    out, i = [], 0
    while i < len(b):
        tag, val, i = dec(b, i)
        out.append((tag, val))
    return out


# ------------------------------------------------------------------ MIB y servidor
class Equipo:
    def __init__(self, nombre, puerto):
        self.nombre, self.puerto = nombre, puerto
        self.mib, self.keys = {}, []
        self.visible = False
        self.lock = threading.Lock()

    def actualizar(self, mib, visible):
        with self.lock:
            self.mib = mib
            self.keys = sorted(mib)
            self.visible = visible

    def get(self, oid):
        with self.lock:
            return self.mib.get(oid, (NO_SUCH_INSTANCE, None))

    def getnext(self, oid):
        with self.lock:
            i = bisect.bisect_right(self.keys, oid)
            if i >= len(self.keys):
                return oid, (END_OF_MIB, None)
            k = self.keys[i]
            return k, self.mib[k]


class Agente:
    def __init__(self, equipos, community="public", log=print):
        """equipos: {nombre: puerto}"""
        self.eq = {n: Equipo(n, p) for n, p in equipos.items()}
        self.community = community.encode()
        self.log = log
        self.socks = {}

    def responder(self, eq, data):
        tag, msg, _ = dec(data)
        parts = dec_seq(msg)
        version = dec_int(parts[0][1])
        if version != 1 or parts[1][1] != self.community:   # solo v2c y la comunidad configurada
            return None
        pdu_tag, pdu = parts[2]
        f = dec_seq(pdu)
        reqid, a1, a2 = dec_int(f[0][1]), dec_int(f[1][1]), dec_int(f[2][1])
        oids = [dec_oid(dec_seq(vb)[0][1]) for _, vb in dec_seq(f[3][1])]
        out = []
        if pdu_tag == GET:
            out = [(o, eq.get(o)) for o in oids]
        elif pdu_tag == GETNEXT:
            out = [eq.getnext(o) for o in oids]
        elif pdu_tag == GETBULK:
            non_rep, max_rep = max(0, a1), max(0, min(a2, 64))
            out = [eq.getnext(o) for o in oids[:non_rep]]
            rep = oids[non_rep:]
            for _ in range(max_rep):
                nxt = [eq.getnext(o) for o in rep]
                out += nxt
                rep = [o for o, _ in nxt]
                if all(v[0] == END_OF_MIB for _, v in nxt):
                    break
        else:
            return None
        vbs = b"".join(tlv(SEQ, enc_oid(o) + enc_value(t, v)) for o, (t, v) in out)
        resp = tlv(RESPONSE, enc_int(reqid) + enc_int(0) + enc_int(0) + tlv(SEQ, vbs))
        return tlv(SEQ, enc_int(1) + tlv(OCTET, self.community) + resp)

    def iniciar(self, host="0.0.0.0"):
        for eq in self.eq.values():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, eq.puerto))
            self.socks[s] = eq
        threading.Thread(target=self._loop, daemon=True).start()
        self.log(f"[snmp] agente emulado en {len(self.eq)} equipos: " +
                 ", ".join(f"{e.nombre}:{e.puerto}" for e in self.eq.values()))

    def _loop(self):
        while True:
            listos, _, _ = select.select(list(self.socks), [], [], 1.0)
            for s in listos:
                try:
                    data, addr = s.recvfrom(65535)
                    eq = self.socks[s]
                    if not eq.visible:
                        continue                      # equipo caído: no responde
                    r = self.responder(eq, data)
                    if r:
                        s.sendto(r, addr)
                except Exception as e:                # una petición mal formada no detiene al agente
                    self.log(f"[snmp] petición ignorada: {e.__class__.__name__}")


# ------------------------------------------------------------------ construcción de MIB
def mib_sistema(nombre, descr, ubicacion, uptime_cs, modelo_oid):
    return {SYS + (1, 0): (OCTET, descr), SYS + (2, 0): (OID, ENTERPRISE + (2,) + modelo_oid),
            SYS + (3, 0): (TIMETICKS, uptime_cs), SYS + (4, 0): (OCTET, "NOC CSC Ibarra <noc@csc.local>"),
            SYS + (5, 0): (OCTET, nombre), SYS + (6, 0): (OCTET, ubicacion)}


def mib_interfaces(ifaces):
    """ifaces: lista de dicts {nombre, alias, tipo, mbps, oper(1/2), in_oct, out_oct, err}"""
    m = {IF_NUMBER: (INTEGER, len(ifaces))}
    for i, f in enumerate(ifaces, 1):
        m.update({
            IF_TABLE + (1, i): (INTEGER, i), IF_TABLE + (2, i): (OCTET, f["nombre"]),
            IF_TABLE + (3, i): (INTEGER, f["tipo"]), IF_TABLE + (5, i): (GAUGE32, min(f["mbps"] * 10 ** 6, 2 ** 32 - 1)),
            IF_TABLE + (7, i): (INTEGER, 1), IF_TABLE + (8, i): (INTEGER, f["oper"]),
            IF_TABLE + (10, i): (COUNTER32, f["in_oct"]), IF_TABLE + (14, i): (COUNTER32, f.get("err", 0)),
            IF_TABLE + (16, i): (COUNTER32, f["out_oct"]), IF_TABLE + (20, i): (COUNTER32, 0),
            IFX_TABLE + (1, i): (OCTET, f["nombre"]), IFX_TABLE + (6, i): (COUNTER64, f["in_oct"]),
            IFX_TABLE + (10, i): (COUNTER64, f["out_oct"]), IFX_TABLE + (15, i): (GAUGE32, f["mbps"]),
            IFX_TABLE + (18, i): (OCTET, f["alias"]),
        })
    return m


def mib_onts(onts):
    """onts: lista de dicts {serie, camara, pon, estado(1/2), rx_cdbm, tx_cdbm, causa(1..4), distancia}"""
    m = {}
    for i, o in enumerate(onts, 1):
        m.update({
            ONT_TABLE + (1, i): (INTEGER, i), ONT_TABLE + (2, i): (OCTET, o["serie"]),
            ONT_TABLE + (3, i): (OCTET, o["camara"]), ONT_TABLE + (4, i): (OCTET, o["pon"]),
            ONT_TABLE + (5, i): (INTEGER, o["estado"]), ONT_TABLE + (6, i): (INTEGER, o["rx_cdbm"]),
            ONT_TABLE + (7, i): (INTEGER, o["tx_cdbm"]), ONT_TABLE + (8, i): (INTEGER, o["causa"]),
            ONT_TABLE + (9, i): (GAUGE32, o["distancia"]),
        })
    return m


def ahora_cs(desde):
    return int((time.time() - desde) * 100)
