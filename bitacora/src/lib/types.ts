/**
 * Modelo de la bitácora parametrizado según «MATRIZ INCIDENCIAS V01» (hojas FORMULARIO, MATRIZ, CATALOGO, LISTAS, GUIA)
 * y el «Listado de incidentes atado a Tipos de captura (15/09/2026)».
 */
export type Estado = 'Abierta' | 'En gestión' | 'Cerrada'
export type Captura = 'T1' | 'T2/T3'
export type TipoAplicado = 'T1' | 'T2' | 'T3'
export type Rol = 'Evaluador de operaciones' | 'Supervisor' | 'Administrador'
export type NombreTurno = 'Diurno' | 'Vespertino' | 'Nocturno'

/** Fila de la tabla CatalogoIncidentes (554 clasificaciones) */
export interface CategoriaCatalogo {
  id: string // CAT-xxx
  n1: string // Nivel 1 · servicio
  n2: string // Nivel 2 · categoría
  n3: string // Nivel 3 · clasificación
  captura: string // T1 | T2/T3
  alerta: string // Rojo | Roja | Naranja | Amarilla | Verde | Azul | Sin alerta en catálogo
  fila: number // fila origen en LISTADO INCIDENTES
}

export interface Camara {
  codigo: string
  nodo: string // arreglo/poste: cámaras con la misma coordenada (1 PTZ + fijas en ángulo)
  posicion: string // PTZ | F1 | F2 | F3 …
  sitio: string // zona (parroquia) según la delimitación barrial; fuera de ella, la del inventario
  tipo: string // Domo PTZ | Fija | Lectura de placas (LPR)
  ambito: string // urbano | rural
  lat: number
  lon: number
  azimut: number // grados, 0 = norte, sentido horario
  fov: number // apertura horizontal en grados (360 = domo PTZ)
  via?: string | null
  alias?: string[] // otros nombres del mismo poste en el KML (p. ej. IBA-155-DOMO)
  barrio?: string // barrio según la delimitación barrial (o el inventario fuera de ella)
  direccion?: string
  referencia?: string // sector / referencia del inventario
  propietario?: string // GADI | ECU 911 | MINEDEC
  analitica?: string
  modelo?: string
  megafono?: boolean // la cámara tiene megáfono (CH-100W)
}

export interface Traza { t: string; e: string; por: string }

/** Detalle complementario (FORMULARIO R6:R20) para Código Plata / Código Azul */
export interface Detalle {
  total?: number | null
  mujeres?: number | null
  hombres?: number | null
  menores?: number | null
  adultosMayores?: number | null
  actitud?: string // Código Plata
  vulnerabilidad?: string // Código Azul
}

/** Fila de RegistroIncidencias (MATRIZ) + campos de cámara y evidencia visual */
export interface Incidencia {
  id: string // INC-<epoch>-<n>
  fecha: string // YYYY-MM-DD (fecha del incidente)
  hora: string // HH:MM:SS (hora del incidente)
  estacion: string
  evaluador: string
  camara: string // código de cámara enfocada
  zona: string
  barrio?: string // autocompletado desde la delimitación barrial
  lat: number
  lon: number
  azimut: number
  fov: number
  n1: string
  n2: string
  n3: string
  idCatalogo: string
  captura: string // captura permitida por catálogo (fotografía histórica)
  tipoAplicado: TipoAplicado
  alerta: string // alerta del catálogo (fotografía histórica)
  verificada: boolean
  autolitico: boolean // confirmación de criterio autolítico (solo CAT-019)
  detalle: Detalle
  observaciones: string // hechos observados / actuaciones confirmadas (R20)
  descripcion: string // descripción automática (B20) congelada al guardar
  evidenciaArchivo: string
  evidenciaUbicacion: string
  evidenciaImg: string | null // fotograma (URL o dataURL)
  registro: string // fecha hora registro (sello)
  estado: Estado
  cierre: string | null // fecha hora cierre
  turnoId: string | null
  traza: Traza[]
  sintetico?: boolean // dato sintético para pruebas de calidad (se puede filtrar y borrar)
}

export interface Turno {
  id: string
  nombre: NombreTurno
  fecha: string
  inicio: string
  fin: string | null
  supervisor: string
  evaluadores: string[]
  novedades: string
  recibe: string
  estado: 'Abierto' | 'Cerrado'
}

/** Registro de Megafonía · tipo de evento «Alerta de Prevención» */
export interface RegistroMegafonia {
  id: string // MEG-<epoch>-<n>
  tipoEvento: 'Alerta de Prevención'
  fecha: string
  hora: string
  estacion: string
  evaluador: string
  camara: string
  lat: number
  lon: number
  barrio: string
  zona: string
  script: string // guion emitido
  veces: number // ≥ 1
  satisfactorio: boolean // ¿Resultado satisfactorio de la megafonía?
  llegoUnidad: boolean // ¿Llegó la unidad de gestión al sitio?
  resueltoUnidad: boolean // ¿Se resolvió con la unidad?
  observaciones: string // obligatorio si no se resolvió con la unidad
  registro: string
  turnoId: string | null
  sintetico?: boolean
}

export interface Usuario { nombre: string; rol: Rol }

export interface Catalogos {
  camaras: Camara[]
  estaciones: string[]
  usuarios: Usuario[]
  actitudes: string[]
  vulnerabilidad: string[]
  scriptsMegafonia: string[] // plantillas del «Script automático»; {barrio}, {zona}, {hora} se reemplazan
}

export interface Sesion { usuario: string; rol: Rol }
