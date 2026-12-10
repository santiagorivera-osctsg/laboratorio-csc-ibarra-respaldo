import { iniciarDetecciones } from "./detecciones.js";

const CAMARAS = ["CAM-U046", "CAM-U101", "CAM-U071", "CAM-U078", "CAM-U058"].map((id) => ({ id, zona: "Urbano Centro" }));
const CONSULTA_MS = 3000;
const CONGELADA_MS = 10000;      // sin avance de imagen: se reconecta
const REINTENTO_MS = 2000;
const RETRASO_S = 3;             // margen para que las detecciones lleguen antes que su imagen
const ATRASO_MAX_S = 8;          // el navegador pausa el video con la página oculta: al volver se salta a la imagen en vivo
const $ = (id) => document.getElementById(id);

// hls.js viene incluido en MediaMTX: el mosaico funciona sin Internet
function cargarHls() {
  return new Promise((ok, mal) => {
    const s = document.createElement("script");
    s.src = `/video/${CAMARAS[0].id}/hls.min.js`;
    s.onload = () => ok(window.Hls);
    s.onerror = () => { s.remove(); mal(new Error("no se pudo cargar el reproductor")); };
    document.head.append(s);
  });
}

class Camara {
  constructor({ id, zona }) {
    this.id = id;
    this.el = $("tpl").content.firstElementChild.cloneNode(true);
    this.video = this.el.querySelector("video");
    this.video.setAttribute("aria-label", `Video en vivo de ${id}`);
    this.el.querySelector("h2").textContent = id;
    this.el.querySelector(".zona").textContent = zona;
    this.canvas = this.el.querySelector("canvas");
    this.conteo = this.el.querySelector(".conteo");
    this.boton = this.el.querySelector("button");
    this.boton.setAttribute("aria-label", `Ampliar ${id}`);
    this.boton.onclick = () => ampliar(this.el.classList.contains("ampliada") ? null : this);
    this.video.addEventListener("timeupdate", () => {
      if (!this.hls || this.video.currentTime === this.ultimoTiempo) return;
      this.ultimoTiempo = this.video.currentTime;
      this.avance = Date.now();
      this.vista = true;
      this.mostrar("vivo", "En vivo");
    });
    this.mostrar("cargando", "Conectando", "Esperando la imagen");
  }

  mostrar(estado, titulo, texto = "") {
    if (this.el.dataset.estado === estado && this.titulo === titulo) return;
    this.titulo = titulo;
    this.el.dataset.estado = estado;
    this.el.querySelector(".estado").textContent = titulo;
    this.el.querySelector(".mensaje strong").textContent = titulo;
    this.el.querySelector(".mensaje span").textContent = texto;
  }

  conectar(Hls) {
    this.mostrar("cargando", "Conectando", "Esperando la imagen");
    this.avance = Date.now();
    const hls = new Hls({ maxLiveSyncPlaybackRate: 1.5, lowLatencyMode: false, liveSyncDuration: RETRASO_S, liveMaxLatencyDuration: ATRASO_MAX_S + RETRASO_S });
    this.hls = hls;
    hls.on(Hls.Events.ERROR, (_, e) => {
      if (!e.fatal || this.hls !== hls) return;
      this.desconectar();
      this.pausaHasta = Date.now() + REINTENTO_MS;
      this.mostrar("cargando", "Reconectando", "Se perdió la imagen; se reintenta solo");
    });
    hls.on(Hls.Events.MANIFEST_PARSED, () => this.video.play().catch(() => {}));
    hls.loadSource(`/video/${this.id}/index.m3u8`);
    hls.attachMedia(this.video);
  }

  ponerAlDia() {
    const vivo = this.hls?.liveSyncPosition;
    if (document.hidden || !vivo) return;
    if (vivo - this.video.currentTime > ATRASO_MAX_S) this.video.currentTime = vivo;
    if (this.video.paused) this.video.play().catch(() => {});
  }

  desconectar() {
    this.hls?.destroy();
    this.hls = null;
  }

  actualizar(Hls, publicada) {
    if (!publicada) {
      this.desconectar();
      const hora = new Date().toLocaleTimeString("es-EC", { hour12: false });
      this.mostrar("caida", "Sin señal", this.vista ? `La cámara no transmite desde las ${hora}` : "La cámara no está transmitiendo");
      return;
    }
    if (this.hls && !document.hidden && Date.now() - this.avance > CONGELADA_MS) this.desconectar();
    if (!this.hls && Date.now() >= (this.pausaHasta ?? 0)) this.conectar(Hls);
    else this.ponerAlDia();
  }

  sinServidor() {
    this.desconectar();
    this.mostrar("caida", "Sin servidor", "El servidor de video no responde; se reintenta solo");
  }
}

const camaras = CAMARAS.map((c) => new Camara(c));
$("mosaico").prepend(...camaras.map((c) => c.el));
$("total").textContent = camaras.length;
$("zabbix").href = `http://${location.hostname}:8080/zabbix.php?action=dashboard.list`;

// Amplía una cámara sobre toda la ventana; null vuelve al mosaico
function ampliar(elegida) {
  camaras.forEach((c) => {
    const ampliada = c === elegida;
    c.el.classList.toggle("ampliada", ampliada);
    c.el.inert = Boolean(elegida) && !ampliada;
    c.boton.textContent = ampliada ? "Volver al mosaico" : "Ampliar";
    c.boton.setAttribute("aria-label", ampliada ? `Cerrar ${c.id} y volver al mosaico` : `Ampliar ${c.id}`);
  });
  document.querySelector(".resumen").inert = Boolean(elegida);
}

let previo = null;

function resumir(vivas, detalle) {
  $("detalle").textContent = detalle;
  if ($("vivas").textContent === String(vivas)) return;
  $("vivas").textContent = vivas;
  $("aviso").textContent = `${vivas} de ${camaras.length} cámaras en vivo`;
}

async function consultar() {
  try {
    const r = await fetch("/api/flujos", { cache: "no-store", signal: AbortSignal.timeout(5000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const { items = [] } = await r.json();
    const Hls = window.Hls ?? (await cargarHls());
    if (!Hls.isSupported()) throw new Error("este navegador no puede reproducir el video");
    const flujos = new Map(items.filter((i) => i.ready).map((i) => [i.name, i.bytesReceived ?? 0]));
    camaras.forEach((c) => c.actualizar(Hls, flujos.has(c.id)));
    const ahora = performance.now();
    const propias = camaras.filter((c) => flujos.has(c.id));
    const bytes = previo ? propias.reduce((s, c) => s + Math.max(0, flujos.get(c.id) - (previo.flujos.get(c.id) ?? flujos.get(c.id))), 0) : 0;
    const mbps = previo ? (bytes * 8) / 1000 / (ahora - previo.ahora) : null;
    previo = { flujos, ahora };
    resumir(propias.length, mbps === null ? "Midiendo el tráfico…" : `${mbps.toFixed(1).replace(".", ",")} Mbps recibidos en total`);
  } catch (e) {
    console.error("[mosaico]", e);
    previo = null;
    camaras.forEach((c) => c.sinServidor());
    resumir(0, `Sin conexión con el servidor de video (${e.message})`);
  } finally {
    setTimeout(consultar, CONSULTA_MS);
  }
}

function reloj() {
  $("reloj").textContent = new Date().toLocaleTimeString("es-EC", { hour12: false });
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape") ampliar(null); });
document.addEventListener("visibilitychange", () => camaras.forEach((c) => {
  c.avance = Date.now();
  c.ponerAlDia();
}));
iniciarDetecciones(camaras, $("recuadros"));
reloj();
setInterval(reloj, 1000);
consultar();
