"""Cliente mínimo de la API JSON-RPC de Zabbix y del protocolo trapper (zabbix_sender)."""
import json
import socket
import struct
import time

import requests


class ZabbixError(Exception):
    pass


class API:
    def __init__(self, url, user, password, timeout=30):
        self.url, self.user, self.password, self.timeout = url, user, password, timeout
        self.token = None
        self._id = 0

    def _post(self, method, params, auth=True):
        self._id += 1
        headers = {"Content-Type": "application/json-rpc"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = {"jsonrpc": "2.0", "method": method, "params": params, "id": self._id}
        r = requests.post(self.url, json=body, headers=headers, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            e = data["error"]
            raise ZabbixError(f"{method}: {e.get('message')} {e.get('data')}")
        return data["result"]

    def login(self):
        self.token = self._post("user.login", {"username": self.user, "password": self.password}, auth=False)
        return self.token

    def version(self):
        return self._post("apiinfo.version", {}, auth=False)

    def call(self, method, params=None):
        return self._post(method, params if params is not None else {})

    def wait_ready(self, intentos=60, espera=5, log=print):
        for i in range(intentos):
            try:
                v = self.version()
                self.login()
                return v
            except ZabbixError:
                raise
            except Exception as e:  # red / servidor aún iniciando
                log(f"Esperando API de Zabbix ({i + 1}/{intentos}): {e.__class__.__name__}")
                time.sleep(espera)
        raise RuntimeError("La API de Zabbix no respondió a tiempo")


ULTIMA_RESPUESTA = ""
_ACTIVO = {}


def _parse_info(resp):
    """Lee la respuesta del servidor: encabezado normal (13 bytes) o 'large packet' (21 bytes)."""
    try:
        if resp[:4] != b"ZBXD":
            return None
        flags = resp[4]
        if flags & 0x02:  # comprimido
            import zlib
            hdr = 21 if flags & 0x04 else 13
            body = zlib.decompress(resp[hdr:])
        else:
            hdr = 21 if flags & 0x04 else 13
            body = resp[hdr:]
        i = body.find(b"{")
        data = json.loads(body[i:].decode("utf-8"))
        if data.get("response") != "success":
            return f"processed: 0; failed: -1; respuesta: {data}"
        return data.get("info", "")
    except Exception:
        return None


def send(server, port, values, lote=500, timeout=15):
    """values: lista de (host, key, value, clock). Devuelve (procesados, fallidos).
    `server` puede ser una lista separada por comas (clúster HA): se usa el primero que responda."""
    nodos = [x.strip() for x in str(server).split(",") if x.strip()]
    if len(nodos) > 1:
        ultimo = None
        orden = sorted(nodos, key=lambda n: n != _ACTIVO.get(str(server)))
        mejor = None
        for n in orden:
            try:
                r = send(n, port, values, lote, timeout)
            except OSError as e:
                ultimo = e
                continue
            if r[0] > 0 or mejor is None:
                mejor = r
            if r[0] > 0:            # el nodo activo procesó los datos
                _ACTIVO[str(server)] = n
                return r
        if mejor is not None:
            return mejor
        raise ultimo
    global ULTIMA_RESPUESTA
    ok = fail = 0
    for i in range(0, len(values), lote):
        chunk = values[i:i + lote]
        payload = json.dumps({
            "request": "sender data",
            "data": [{"host": h, "key": k, "value": str(v), "clock": int(c)} for h, k, v, c in chunk],
        }).encode("utf-8")
        packet = b"ZBXD\x01" + struct.pack("<II", len(payload), 0) + payload
        with socket.create_connection((server, port), timeout=timeout) as s:
            s.sendall(packet)
            resp = b""
            while True:
                part = s.recv(4096)
                if not part:
                    break
                resp += part
        info = _parse_info(resp)
        ULTIMA_RESPUESTA = info if info is not None else repr(resp[:200])
        if info is None:
            fail += len(chunk)
            continue
        campos = dict(p.strip().split(": ", 1) for p in info.split(";") if ": " in p)
        ok += int(float(campos.get("processed", 0)))
        fail += int(float(campos.get("failed", 0)))
    return ok, fail
