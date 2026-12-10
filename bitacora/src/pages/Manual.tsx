import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import {
  BookOpenCheck, Search, LogIn, PanelLeftClose, Clock, PlusCircle, Megaphone, MapPin, ClipboardList, Map, BookOpen,
  BarChart3, Settings, ShieldCheck, HelpCircle, Lightbulb, AlertTriangle,
} from 'lucide-react'
import { PageHeader } from '../components/ui'

/** Paso numerado */
function Pasos({ items }: { items: ReactNode[] }) {
  return (
    <ol className="space-y-2">
      {items.map((t, k) => (
        <li key={k} className="flex gap-3">
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-white">{k + 1}</span>
          <span className="text-sm leading-relaxed text-slate-700">{t}</span>
        </li>
      ))}
    </ol>
  )
}
function Nota({ children, tipo = 'tip' }: { children: ReactNode; tipo?: 'tip' | 'aviso' }) {
  const Icono = tipo === 'tip' ? Lightbulb : AlertTriangle
  return (
    <p className={`flex gap-2 rounded-lg border px-3 py-2 text-sm ${tipo === 'tip' ? 'border-sky-200 bg-sky-50 text-sky-900' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
      <Icono className="mt-0.5 h-4 w-4 shrink-0" /><span>{children}</span>
    </p>
  )
}
const B = ({ children }: { children: ReactNode }) => <b className="font-semibold text-slate-900">{children}</b>

/**
 * Captura de pantalla con marcadores numerados. Cada marca: [x %, y %, texto] sobre la imagen (1600×894, capturada a 1440×805).
 * Clic en la imagen la abre en tamaño completo.
 */
type Marca = [number, number, string]
function Figura({ src, titulo, marcas }: { src: string; titulo: string; marcas: Marca[] }) {
  return (
    <figure className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
      <a href={src} target="_blank" rel="noreferrer" className="relative block" title="Ver en tamaño completo">
        <img src={src} alt={`Pantalla: ${titulo}`} loading="lazy" className="block w-full" width={1600} height={894} />
        {marcas.map(([x, y], k) => (
          <span key={k} aria-hidden className="absolute flex h-7 w-7 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-2 border-white bg-primary text-xs font-bold text-white shadow-lg ring-2 ring-primary/30"
            style={{ left: `${x}%`, top: `${y}%` }}>{k + 1}</span>
        ))}
      </a>
      <figcaption className="border-t border-slate-200 bg-white px-4 py-3">
        <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-slate-500">{titulo}</div>
        <ol className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
          {marcas.map(([, , t], k) => (
            <li key={k} className="flex gap-2 text-xs text-slate-700">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-white">{k + 1}</span>{t}
            </li>
          ))}
        </ol>
      </figcaption>
    </figure>
  )
}

interface Seccion { id: string; titulo: string; icono: typeof BookOpen; texto: string; cuerpo: ReactNode; ir?: { a: string; texto: string } }

const SECCIONES: Seccion[] = [
  {
    id: 'inicio', titulo: 'Qué es la bitácora', icono: BookOpenCheck,
    texto: 'bitácora registro incidencias videoevaluación sala cesc ibarra catálogo megafonía turnos',
    cuerpo: <>
      <p>La bitácora reemplaza a la «MATRIZ INCIDENCIAS» en Excel. Sirve para que la sala de videovigilancia del Centro de Seguridad Ciudadana de Ibarra registre y tipifique lo que observa en las cámaras, haga seguimiento hasta el cierre y entregue el turno con un acta.</p>
      <ul className="ml-5 list-disc space-y-1">
        <li><B>Incidencias:</B> se clasifican con el catálogo oficial de 554 clasificaciones (Nivel 1 → 2 → 3).</li>
        <li><B>Alertas de prevención por megafonía:</B> cada mensaje emitido por los megáfonos de los postes.</li>
        <li><B>Cámaras:</B> 926 cámaras en 238 postes, con coordenadas exactas; el barrio y la zona salen de la delimitación barrial de Ibarra.</li>
      </ul>
      <Nota>Los registros marcados como «sintético» son datos de ejemplo para practicar. Se pueden filtrar en la Matriz con «Origen del dato».</Nota>
    </>,
  },
  {
    id: 'ingreso', titulo: 'Ingreso y roles', icono: LogIn,
    texto: 'ingresar login usuario rol evaluador supervisor administrador acceso sala salir',
    cuerpo: <>
      <Pasos items={[
        <>Si el equipo lo pide, ingrese primero con la <B>cuenta de acceso de sala</B> (correo y clave que entrega el supervisor).</>,
        <>En «Ingreso a sala» elija su <B>nombre</B> en la lista <B>Usuario</B> y pulse <B>Ingresar</B>.</>,
        <>Para terminar, pulse <B>Salir</B> arriba a la derecha.</>,
      ]} />
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="bg-slate-50"><th className="th">Rol</th><th className="th">Puede</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            <tr><td className="td font-semibold">Evaluador de operaciones</td><td className="td">Registrar incidencias y megafonía, dar seguimiento, agregar notas y evidencia, consultar mapa, catálogo y reportes.</td></tr>
            <tr><td className="td font-semibold">Supervisor</td><td className="td">Todo lo anterior + abrir y cerrar turnos, borrar registros y administrar los catálogos.</td></tr>
            <tr><td className="td font-semibold">Administrador</td><td className="td">Igual que supervisor.</td></tr>
          </tbody>
        </table>
      </div>
      <Nota tipo="aviso">Cada estación la usa un solo evaluador. Ingrese siempre con su propio nombre: queda en la trazabilidad de cada registro.</Nota>
    </>,
  },
  {
    id: 'pantalla', titulo: 'La pantalla y el menú', icono: PanelLeftClose,
    texto: 'menú lateral plegar ocultar mostrar íconos turno reloj encabezado espacio',
    cuerpo: <>
      <ul className="ml-5 list-disc space-y-1">
        <li><B>Menú lateral</B> (izquierda): Operación de sala, Consulta y Administración. El número junto a «Matriz de incidencias» son las incidencias sin cerrar.</li>
        <li><B>Plegar el menú:</B> pulse el ícono <PanelLeftClose className="inline h-4 w-4" /> arriba a la izquierda (junto al turno) o «Ocultar menú» al pie del menú. Quedan solo los íconos; pase el mouse sobre ellos para ver su nombre. La app recuerda su preferencia.</li>
        <li><B>Encabezado:</B> muestra el turno abierto y su supervisor, la fecha y hora, y el usuario con su rol.</li>
        <li><B>Manual de usuario:</B> siempre disponible al pie del menú y con el ícono <HelpCircle className="inline h-4 w-4" /> del encabezado.</li>
      </ul>
      <Figura src="/manual/inicio.webp" titulo="Inicio y menú" marcas={[
        [16.6, 28.5, 'Menú lateral: módulos de la sala'], [20.1, 7.4, 'Plegar o mostrar el menú'], [31.3, 7.4, 'Turno abierto y supervisor'],
        [79.7, 7.4, 'Manual de usuario (ayuda)'], [16.6, 84.5, 'Manual de usuario al pie del menú'], [19.8, 36.2, 'Accesos rápidos'], [26, 43, 'Indicadores del turno'],
      ]} />
    </>,
  },
  {
    id: 'turnos', titulo: 'Turnos y entrega', icono: Clock, ir: { a: '/turnos', texto: 'Ir a Turnos y entrega' },
    texto: 'turno abrir cerrar entrega acta novedades recibe supervisor diurno vespertino nocturno imprimir',
    cuerpo: <>
      <p>Cada registro se asocia al turno abierto. Si no hay turno abierto, el encabezado lo avisa y los registros quedan sin turno.</p>
      <Pasos items={[
        <><B>Abrir turno</B> (supervisor): en «Turnos y entrega», «Apertura de turno», elija turno (Diurno, Vespertino, Nocturno), supervisor y los evaluadores en sala.</>,
        <><B>Cerrar turno</B> (supervisor): en «Cierre y entrega del turno» escriba las <B>novedades para la entrega</B> y quién <B>recibe el turno</B>.</>,
        <>Se genera el <B>Acta de entrega de turno</B> con las incidencias del turno. Pulse <B>Imprimir acta</B> (sale en horizontal). Las actas anteriores están en «Historial de turnos» → <B>Acta</B>.</>,
      ]} />
      <Figura src="/manual/turnos.webp" titulo="Turnos y entrega" marcas={[
        [20, 23.5, 'Turno en curso: supervisor y evaluadores'], [20, 69.2, 'Novedades para la entrega'], [20, 88, 'Quién recibe el turno'],
        [42.5, 91.6, 'Cerrar turno y generar el acta'], [67, 22.9, 'Historial de turnos'], [90.6, 40, 'Acta del turno (imprimir)'],
      ]} />
    </>,
  },
  {
    id: 'incidencia', titulo: 'Registrar una incidencia', icono: PlusCircle, ir: { a: '/nuevo', texto: 'Ir a Registrar incidencia' },
    texto: 'registrar incidencia nivel servicio categoría clasificación búsqueda captura tipo t1 t2 t3 verificada guardar matriz evidencia fotograma hechos observados código plata azul',
    cuerpo: <>
      <Pasos items={[
        <><B>Datos del incidente</B> (franja superior): fecha, hora, estación y evaluador. Marque <B>Incidencia verificada = Sí</B> cuando lo haya confirmado en video.</>,
        <><B>Punto de observación:</B> elija el poste y la cámara (ver «Cámara, barrio y zona»).</>,
        <><B>Clasificación:</B> escriba en «Búsqueda rápida» (ej. «choque», «libadores», «CAT-147») y elija el resultado, o seleccione Nivel 1 → Nivel 2 → Nivel 3. Al cambiar un nivel se limpian los inferiores.</>,
        <>Revise la línea del catálogo (<B>ID, alerta y captura</B>) y elija el <B>tipo de captura aplicado</B>: si el catálogo dice T1, queda T1; si dice T2/T3, elija T2 o T3.</>,
        <><B>Detalle complementario:</B> escriba los hechos observados y actuaciones confirmadas. En Servicios municipales › Código Plata / Código Azul aparecen además cantidad, desglose, actitud o vulnerabilidad.</>,
        <><B>Evidencia</B> (opcional): adjunte el fotograma y complete juntos el nombre del archivo y su ubicación (texto, no enlace).</>,
        <>Cuando la barra superior diga <B>LISTO PARA GUARDAR</B>, pulse <B>Guardar en matriz</B> (vuelve a la Matriz) o <B>Guardar y nuevo</B> (limpia el formulario y conserva cámara, estación y evaluador).</>,
      ]} />
      <Figura src="/manual/registrar.webp" titulo="Registrar incidencia" marcas={[
        [20, 29.8, 'Datos del incidente: fecha, hora, estación, evaluador'], [76.6, 21.7, 'Incidencia verificada (Sí / No)'], [40, 49, 'Buscar poste y elegir el nodo'],
        [20, 58.9, 'Cámara enfocada del poste'], [42, 86, 'Mapa con los sectores de visión'], [66.6, 49, 'Búsqueda rápida en el catálogo'],
        [66.6, 67.2, 'Niveles 1 → 2 → 3'], [66.6, 82.8, 'ID, alerta y captura del catálogo'], [66.6, 92.2, 'Tipo de captura aplicado'],
        [20.5, 11.1, 'Barra de estado'], [73.2, 11.1, 'Guardar en matriz / Guardar y nuevo'],
      ]} />
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="bg-slate-50"><th className="th">Mensaje de la barra</th><th className="th">Qué hacer</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            <tr><td className="td font-semibold">REVISAR: selecciones de niveles incompatibles</td><td className="td">Complete Nivel 1, 2 y 3 (o use la búsqueda rápida).</td></tr>
            <tr><td className="td font-semibold">INCOMPLETO: completar los campos obligatorios</td><td className="td">Falta alguno de: fecha, hora, estación, evaluador, cámara, latitud, longitud o tipo aplicado. La barra los enumera.</td></tr>
            <tr><td className="td font-semibold">PENDIENTE: confirmar incidencia verificada</td><td className="td">Marque «Incidencia verificada = Sí».</td></tr>
            <tr><td className="td font-semibold">REVISAR: tipo aplicado no permitido</td><td className="td">Elija un tipo que el catálogo permita.</td></tr>
            <tr><td className="td font-semibold">PENDIENTE: confirmar criterio autolítico</td><td className="td">Solo CAT-019: marque la confirmación del criterio autolítico.</td></tr>
            <tr><td className="td font-semibold">PENDIENTE: evidencia incompleta</td><td className="td">Complete juntos el nombre y la ubicación de la evidencia, o deje ambos vacíos.</td></tr>
            <tr><td className="td font-semibold">LISTO con alerta pendiente en catálogo</td><td className="td">Se puede guardar; la clasificación aún no tiene alerta en el catálogo.</td></tr>
            <tr><td className="td font-semibold">YA GUARDADO EN MATRIZ</td><td className="td">Ya existe un registro con la misma fecha, hora, estación, cámara y clasificación. No lo repita.</td></tr>
          </tbody>
        </table>
      </div>
      <Nota>Desde el Mapa de cámaras, «Registrar incidencia en …» abre el formulario con la cámara ya elegida.</Nota>
    </>,
  },
  {
    id: 'megafonia', titulo: 'Registro de Megafonía', icono: Megaphone, ir: { a: '/megafonia', texto: 'Ir a Registro de Megafonía' },
    texto: 'megafonía megáfono alerta prevención script guion número veces resultado satisfactorio unidad gestión sitio resolvió observaciones pasos siguientes',
    cuerpo: <>
      <p>Se usa cada vez que la sala emite un mensaje preventivo por el megáfono de un poste. El tipo de evento es siempre <B>Alerta de Prevención</B>. Se llega por la pestaña junto a «Registrar incidencia» o desde el menú.</p>
      <Pasos items={[
        <><B>Datos de la alerta:</B> fecha, hora, estación y evaluador.</>,
        <><B>Ubicación:</B> elija el poste. Solo se listan los <B>234 postes con megáfono</B>. Barrio y zona se completan solos.</>,
        <><B>1. Script automático:</B> elija una plantilla; el texto se completa con el barrio. Puede editarlo; «volver a la plantilla» deshace los cambios.</>,
        <><B>2. Número de veces</B> que se emitió el mensaje (entero, mínimo 1).</>,
        <>Responda <B>3. ¿Resultado satisfactorio de la megafonía?</B>, <B>4. ¿Llegó la unidad de gestión al sitio?</B> y <B>5. ¿Se resolvió con la unidad?</B></>,
        <>Si responde <B>«No» en cualquiera de las preguntas 3, 4 o 5</B>, se abre <B>6. Observaciones / Pasos siguientes a tomar</B>, que es obligatorio. La etiqueta indica el motivo.</>,
        <>Pulse <B>Guardar registro</B>. Queda con fecha y hora, estación, latitud/longitud, barrio y zona.</>,
      ]} />
      <Figura src="/manual/megafonia.webp" titulo="Registro de Megafonía: datos y ubicación" marcas={[
        [20, 29, 'Datos de la alerta'], [76.8, 21.5, 'Tipo de evento: Alerta de Prevención'], [38.8, 51.4, 'Poste con megáfono'],
        [27.2, 77.7, 'Mapa del poste'], [66, 48.4, 'Formulario de megafonía'], [83.3, 11.1, 'Guardar registro'],
      ]} />
      <Figura src="/manual/megafonia-formulario.webp" titulo="Formulario de megafonía" marcas={[
        [66.3, 24.8, 'Script automático (plantilla editable)'], [66.3, 50.2, 'Número de veces'], [66.3, 58.2, '¿Resultado satisfactorio?'],
        [66.3, 66.4, '¿Llegó la unidad de gestión al sitio?'], [66.3, 73.6, '¿Se resolvió con la unidad?'],
        [66.3, 87.4, 'Observaciones: se abre con cualquier «No»'], [19.5, 86.5, 'Barrio y zona automáticos'], [83.3, 11, 'Guardar registro'],
      ]} />
      <p>Debajo del formulario están los indicadores (alertas, % satisfactorio, % llegó la unidad, con pasos siguientes), la tabla de registros con filtro y el botón <B>CSV</B> para exportar.</p>
      <Nota>Los textos de las plantillas los mantiene el supervisor en Catálogos › Scripts de megafonía.</Nota>
    </>,
  },
  {
    id: 'camara', titulo: 'Cámara, barrio y zona', icono: MapPin,
    texto: 'cámara poste nodo buscar ptz fija lpr mapa latitud longitud azimut barrio zona parroquia delimitación inventario',
    cuerpo: <>
      <Pasos items={[
        <>En <B>Buscar poste</B> escriba un código (IBA-035), barrio o dirección; la lista <B>Nodo / poste</B> se filtra.</>,
        <>Elija el poste en la lista o haga clic en el <B>punto negro</B> del mapa. Se selecciona la cámara PTZ.</>,
        <>Para otra cámara del poste use los botones <B>PTZ, F1–F3 (fijas)</B> y <B>L1–L3 (lectura de placas)</B>, o haga clic en su sector de color en el mapa.</>,
        <><B>Latitud, longitud y azimut</B> se llenan con los datos del inventario. En una PTZ, ajuste el azimut hacia donde apuntaba.</>,
        <><B>Barrio y Zona</B> se llenan solos con la delimitación barrial oficial. Si el punto está fuera de ella (parroquias rurales), se toma el barrio y la parroquia del poste más cercano del inventario.</>,
      ]} />
      <Nota>Si cambia latitud o longitud a mano, barrio y zona se recalculan para el nuevo punto.</Nota>
    </>,
  },
  {
    id: 'matriz', titulo: 'Matriz y seguimiento de incidencias', icono: ClipboardList, ir: { a: '/bitacora', texto: 'Ir a la Matriz' },
    texto: 'matriz filtros buscar exportar csv detalle estado abierta en gestión cerrada cierre nota trazabilidad evidencia borrar origen sintético',
    cuerpo: <>
      <ul className="ml-5 list-disc space-y-1">
        <li><B>Filtros:</B> búsqueda libre (ID, CAT, clasificación, cámara, hechos) y listas de servicio, alerta, estado, tipo aplicado, estación, evaluador, zona, cámara, origen del dato y fechas. «Limpiar filtros» los borra.</li>
        <li><B>CSV matriz:</B> descarga lo que está en vista (se abre en Excel).</li>
        <li><B>Detalle:</B> clic en una fila. Muestra cámara, barrio y zona, evidencia, descripción y trazabilidad. Se cierra con la <B>X</B>.</li>
      </ul>
      <Figura src="/manual/matriz.webp" titulo="Matriz de incidencias" marcas={[
        [20.3, 27.5, 'Búsqueda libre'], [20.3, 36.6, 'Filtros por servicio, alerta, estado, zona, fechas…'], [64.5, 14.7, 'Limpiar filtros'],
        [74.4, 14.7, 'Descargar CSV'], [19.6, 56, 'Indicadores de lo que está en vista'], [19.6, 93.5, 'Clic en una fila para ver el detalle'],
      ]} />
      <Pasos items={[
        <>Las incidencias empiezan <B>Abierta</B>. En el detalle pulse <B>Pasar a «En gestión»</B> cuando se esté atendiendo.</>,
        <>Agregue cada actuación confirmada en «Agregar actuación confirmada…»: queda en la <B>trazabilidad</B> con su nombre y la hora.</>,
        <>Cuando termine, pulse <B>Cerrar incidencia</B>. Se registra la fecha y hora actuales; no se puede cerrar antes de la hora del incidente y el cierre no se modifica.</>,
        <>Puede <B>adjuntar o reemplazar el fotograma</B> desde el detalle.</>,
        <>Supervisores: <B>Borrar registro</B> pide escribir el ID para confirmar.</>,
      ]} />
      <Figura src="/manual/detalle-seguimiento.webp" titulo="Detalle y seguimiento de una incidencia" marcas={[
        [61.5, 8.6, 'Estado, alerta y tipo'], [61.5, 29.7, 'Cámara, barrio y zona'], [61.5, 73.5, 'Pasar a «En gestión»'],
        [74.6, 73.5, 'Cerrar incidencia'], [86.5, 73.5, 'Borrar registro (supervisor)'], [61.5, 79.3, 'Trazabilidad'],
        [61.5, 95.2, 'Agregar actuación confirmada'], [95.3, 4.2, 'Cerrar el detalle (X)'],
      ]} />
    </>,
  },
  {
    id: 'mapa', titulo: 'Mapa de cámaras', icono: Map, ir: { a: '/mapa', texto: 'Ir al Mapa' },
    texto: 'mapa nodos cámaras sectores visión zona parroquia incidencias del nodo',
    cuerpo: <>
      <ul className="ml-5 list-disc space-y-1">
        <li>Filtre por <B>Zona (parroquia)</B> y active «Mostrar sectores de visión» para ver todos los ángulos.</li>
        <li>Clic en un poste: dirección, propietario, modelo, megáfono, cámaras del arreglo e <B>incidencias del nodo</B>.</li>
        <li>Colores: PTZ rojo (círculo punteado), Fija 1 azul, Fija 2 naranja, Fija 3 verde, LPR morado.</li>
      </ul>
      <Figura src="/manual/mapa.webp" titulo="Mapa de nodos y cámaras" marcas={[
        [20, 27.4, 'Filtrar por zona (parroquia)'], [83.5, 15.8, 'Mostrar sectores de visión'], [43.5, 57.5, 'Poste seleccionado'],
        [69.8, 28.3, 'Datos del poste'], [69.8, 45, 'Cámaras del poste'], [70.3, 65.8, 'Registrar incidencia en esa cámara'], [69.8, 71, 'Incidencias del nodo'],
      ]} />
    </>,
  },
  {
    id: 'consulta', titulo: 'Catálogo y reportes', icono: BarChart3, ir: { a: '/reportes', texto: 'Ir a Reportes' },
    texto: 'catálogo incidentes reglas captura excepciones reportes indicadores dashboard período agrupar exportar',
    cuerpo: <>
      <ul className="ml-5 list-disc space-y-1">
        <li><B>Catálogo de incidentes:</B> las 554 clasificaciones con su captura y alerta, reglas de captura y excepciones. Búsqueda por CAT, categoría o clasificación.</li>
        <li><B>Reportes e indicadores:</B> elija el período; muestra incidencias por día y por hora, por alerta, clasificaciones más frecuentes y tiempos hasta cierre (promedio y mediana). «Agrupar por» cambia la dimensión. Exporta a CSV.</li>
        <li>El panel <B>Calidad de la información</B> muestra registros sin evidencia, registrados tarde o sin cierre.</li>
      </ul>
    </>,
  },
  {
    id: 'admin', titulo: 'Catálogos de la sala (supervisores)', icono: Settings, ir: { a: '/catalogos', texto: 'Ir a Catálogos' },
    texto: 'administración catálogos cámaras estaciones usuarios evaluadores actitudes vulnerabilidad scripts megafonía coordenadas azimut',
    cuerpo: <>
      <ul className="ml-5 list-disc space-y-1">
        <li><B>Cámaras:</B> corregir tipo, coordenadas, azimut y apertura. Al mover un poste, su barrio y zona se recalculan.</li>
        <li><B>Estaciones</B> (11), <B>evaluadores y usuarios</B>, <B>actitudes</B> (Código Plata), <B>vulnerabilidad</B> (Código Azul) y <B>scripts de megafonía</B>.</li>
        <li>En los scripts puede usar <code className="rounded bg-slate-100 px-1">{'{barrio}'}</code>, <code className="rounded bg-slate-100 px-1">{'{zona}'}</code> y <code className="rounded bg-slate-100 px-1">{'{hora}'}</code>.</li>
      </ul>
      <Nota tipo="aviso">Los cambios se aplican de inmediato en todas las pantallas de la sala.</Nota>
    </>,
  },
  {
    id: 'reglas', titulo: 'Reglas clave', icono: ShieldCheck,
    texto: 'reglas obligatorios duplicado estados cierre captura t1 t2 t3 alerta rojo roja código plata azul autolítico',
    cuerpo: <>
      <ul className="ml-5 list-disc space-y-1">
        <li><B>Obligatorios:</B> fecha, hora, estación, evaluador, cámara, latitud, longitud, tipo aplicado y verificada = Sí.</li>
        <li><B>Duplicado:</B> misma fecha + hora + estación + cámara + clasificación.</li>
        <li><B>Captura:</B> T1 → tipo T1; T2/T3 → tipo T2 o T3. La alerta se toma del catálogo tal cual.</li>
        <li><B>Estados:</B> Abierta → En gestión → Cerrada. El tiempo hasta cierre se mide desde la hora del incidente.</li>
        <li><B>Megafonía:</B> observaciones obligatorias si hay algún «No» en las preguntas 3, 4 o 5.</li>
        <li>Registre <B>solo hechos y actuaciones confirmados</B>.</li>
      </ul>
    </>,
  },
  {
    id: 'faq', titulo: 'Preguntas frecuentes', icono: HelpCircle,
    texto: 'preguntas frecuentes no aparece cámara poste barrio vacío guardar deshabilitado turno error base de datos recargar',
    cuerpo: <>
      <dl className="space-y-3">
        {[
          ['No puedo guardar: el botón está gris.', 'Lea la barra de estado: indica exactamente qué falta (ver la tabla de mensajes en «Registrar una incidencia»).'],
          ['No encuentro un poste en Megafonía.', 'Solo aparecen los postes con megáfono. Para otros postes use «Registrar incidencia».'],
          ['Barrio y Zona quedan en «—».', 'El punto está a más de 1,5 km de cualquier poste y fuera de la delimitación barrial. Revise las coordenadas.'],
          ['Mis registros no quedan en un turno.', 'No había turno abierto. Pida al supervisor que abra el turno en «Turnos y entrega».'],
          ['Aparece «No se pudo guardar en la base de datos».', 'Revise la conexión; la app recarga los datos. Vuelva a intentar y, si persiste, avise al supervisor.'],
          ['No veo un cambio que hizo otra estación.', 'Los cambios llegan en vivo; si no aparece, recargue la página (F5).'],
        ].map(([p, r]) => (
          <div key={p} className="rounded-lg border border-slate-200 p-3">
            <dt className="text-sm font-semibold text-slate-900">{p}</dt>
            <dd className="mt-1 text-sm text-slate-600">{r}</dd>
          </div>
        ))}
      </dl>
    </>,
  },
  {
    id: 'glosario', titulo: 'Glosario', icono: BookOpen,
    texto: 'glosario ptz fija lpr azimut fov nodo poste cat código plata azul t1 t2 t3 vms',
    cuerpo: <>
      <dl className="grid gap-2 sm:grid-cols-2">
        {[
          ['PTZ', 'Cámara domo motorizada (gira 360°).'], ['Fija (F1–F3)', 'Cámara fija con un sector de visión.'],
          ['LPR (L1–L3)', 'Cámara de lectura de placas.'], ['Nodo / poste', 'Grupo de cámaras en la misma coordenada.'],
          ['Azimut', 'Dirección a la que apunta la cámara (0° = norte, sentido horario).'], ['CAT-xxx', 'ID de la clasificación del catálogo.'],
          ['T1 / T2 / T3', 'Tipo de captura aplicado según el catálogo.'], ['Código Plata / Azul', 'Detalle de personas en Servicios municipales.'],
          ['Zona', 'Parroquia del punto según la delimitación barrial.'], ['Alerta de Prevención', 'Tipo de evento de los registros de megafonía.'],
        ].map(([t, d]) => <div key={t} className="rounded-lg bg-slate-50 px-3 py-2 text-sm"><dt className="font-semibold text-slate-900">{t}</dt><dd className="text-slate-600">{d}</dd></div>)}
      </dl>
    </>,
  },
]

const normalizar = (s: string) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')

export default function Manual() {
  const [q, setQ] = useState('')
  const visibles = useMemo(() => {
    const t = normalizar(q.trim())
    return t ? SECCIONES.filter(s => normalizar(`${s.titulo} ${s.texto}`).includes(t)) : SECCIONES
  }, [q])

  return (
    <div className="mx-auto max-w-[1300px]">
      <PageHeader kicker="Ayuda · Bitácora CESC Ibarra" titulo="Manual de usuario">
        <div className="relative w-72 max-w-full">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" placeholder="Buscar en el manual…" value={q} onChange={e => setQ(e.target.value)} aria-label="Buscar en el manual" />
        </div>
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[240px_minmax(0,1fr)]">
        {/* índice */}
        <nav className="self-start lg:sticky lg:top-20" aria-label="Contenido del manual">
          <div className="card p-3">
            <div className="section-title mb-2 px-2">Contenido</div>
            <ul className="space-y-0.5">
              {SECCIONES.map(s => {
                const Icono = s.icono
                const on = visibles.includes(s)
                return (
                  <li key={s.id}>
                    <a href={`#${s.id}`} onClick={e => { e.preventDefault(); document.getElementById(s.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }}
                      className={`flex items-center gap-2 rounded-md px-2 py-1.5 text-sm ${on ? 'text-slate-700 hover:bg-primary-soft hover:text-primary' : 'pointer-events-none text-slate-300'}`}>
                      <Icono className="h-4 w-4 shrink-0" />{s.titulo}
                    </a>
                  </li>
                )
              })}
            </ul>
          </div>
        </nav>

        {/* secciones */}
        <div className="min-w-0 space-y-5">
          {visibles.map(s => {
            const Icono = s.icono
            return (
              <section key={s.id} id={s.id} className="card scroll-mt-20 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900"><Icono className="h-5 w-5 text-primary" />{s.titulo}</h2>
                  {s.ir && <Link to={s.ir.a} className="text-xs font-semibold text-primary hover:underline">{s.ir.texto} →</Link>}
                </div>
                <div className="space-y-3 text-sm leading-relaxed text-slate-700">{s.cuerpo}</div>
              </section>
            )
          })}
          {visibles.length === 0 && <p className="card text-sm text-slate-500">No hay secciones que coincidan con «{q}».</p>}
        </div>
      </div>
    </div>
  )
}
