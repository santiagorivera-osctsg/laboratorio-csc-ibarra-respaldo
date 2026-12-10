// Recuadros de la analítica sobre el video. Cada detección trae la hora de su cuadro y se dibuja cuando el reproductor
// llega a esa hora, porque el video HLS se ve con unos segundos de retraso.
const CONSULTA_MS = 1000;
const DIBUJO_MS = 100;
const MEMORIA_S = 20;
const DESFASE_MAX_S = 0.8;       // más lejos que esto, el recuadro ya no corresponde a la imagen
const NOMBRES = { persona: ["persona", "personas"], vehiculo: ["vehículo", "vehículos"], bicicleta: ["bicicleta", "bicicletas"] };
const estilo = getComputedStyle(document.documentElement);
const COLORES = Object.fromEntries(Object.keys(NOMBRES).map((c) => [c, estilo.getPropertyValue(`--${c}`).trim()]));

const datos = new Map();         // cámara → { activa, cuadros }
let ultima = 0;

async function consultar() {
  try {
    const r = await fetch(`/api/detecciones?desde=${ultima}`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const { ahora, camaras } = await r.json();
    for (const [id, { activa, cuadros }] of Object.entries(camaras)) {
      const previos = (datos.get(id)?.cuadros ?? []).filter((c) => c.t > ahora - MEMORIA_S);
      const conocido = previos.at(-1)?.t ?? 0;
      datos.set(id, { activa, cuadros: [...previos, ...cuadros.filter((c) => c.t > conocido)] });
    }
    ultima = ahora - 2;          // margen: un cuadro puede terminar de analizarse después de la consulta
  } catch (e) {
    console.error("[detecciones]", e);
    datos.forEach((d, id) => datos.set(id, { ...d, activa: false }));
  } finally {
    setTimeout(consultar, CONSULTA_MS);
  }
}

function cuadroDe(camara) {
  const hora = camara.hls?.playingDate?.getTime() / 1000;
  const d = datos.get(camara.id);
  if (!hora || !d) return null;
  let mejor = null;
  for (const c of d.cuadros) if (!mejor || Math.abs(c.t - hora) < Math.abs(mejor.t - hora)) mejor = c;
  return mejor && Math.abs(mejor.t - hora) <= DESFASE_MAX_S ? mejor : null;
}

function dibujar(camara, cajas) {
  const { canvas, video } = camara;
  const px = window.devicePixelRatio || 1;
  const [ancho, alto] = [canvas.clientWidth, canvas.clientHeight];
  if (canvas.width !== Math.round(ancho * px) || canvas.height !== Math.round(alto * px)) {
    canvas.width = Math.round(ancho * px);
    canvas.height = Math.round(alto * px);
  }
  const g = canvas.getContext("2d");
  g.setTransform(px, 0, 0, px, 0, 0);
  g.clearRect(0, 0, ancho, alto);
  if (!cajas.length || !video.videoWidth) return;
  const k = Math.min(ancho / video.videoWidth, alto / video.videoHeight);      // igual que object-fit: contain
  const [w, h] = [video.videoWidth * k, video.videoHeight * k];
  const [x0, y0] = [(ancho - w) / 2, (alto - h) / 2];
  g.lineWidth = 2;
  g.font = "600 13px system-ui, sans-serif";
  for (const [clase, conf, x, y, cw, ch] of cajas) {
    const [cx, cy] = [x0 + x * w, y0 + y * h];
    const texto = `${NOMBRES[clase][0]} ${Math.round(conf * 100)} %`;
    g.strokeStyle = g.fillStyle = COLORES[clase];
    g.strokeRect(cx, cy, cw * w, ch * h);
    const ty = Math.max(y0, cy - 18);
    g.fillRect(cx - 1, ty, g.measureText(texto).width + 8, 18);
    g.fillStyle = "#000";
    g.fillText(texto, cx + 3, ty + 13);
  }
}

function resumen(cajas) {
  const partes = Object.entries(NOMBRES).map(([c, [uno, varios]]) => [cajas.filter((x) => x[0] === c).length, uno, varios]).filter(([n]) => n);
  return partes.length ? partes.map(([n, uno, varios]) => `${n} ${n === 1 ? uno : varios}`).join(" · ") : "Sin detecciones";
}

export function iniciarDetecciones(camaras, interruptor) {
  consultar();
  setInterval(() => {
    for (const c of camaras) {
      const enVivo = c.el.dataset.estado === "vivo";
      const cuadro = enVivo ? cuadroDe(c) : null;
      dibujar(c, cuadro && interruptor.checked ? cuadro.cajas : []);
      const d = datos.get(c.id);
      const texto = !enVivo || !d ? "" : cuadro ? resumen(cuadro.cajas) : d.activa ? "Sincronizando analítica" : "Analítica detenida";
      if (c.conteo.textContent !== texto) c.conteo.textContent = texto;
    }
  }, DIBUJO_MS);
}
