// Ciclo de vida de la Nota Técnica (mismo esquema que backend/app/core/ciclo_nt.py).
//   ① Proyección (Nueva NT RCV) → ② Concertación → ③ Evaluación NT → ④ Seguimiento NT
// Fuente ÚNICA de etiquetas de estado para todo el frontend (antes cada pantalla tenía la suya).

export const ETAPAS = {
  PROYECCION:   { orden: 1, nombre: 'Proyección',   modulo: 'Nueva Nota Técnica RCV' },
  CONCERTACION: { orden: 2, nombre: 'Concertación', modulo: 'Concertación' },
  EVALUACION:   { orden: 3, nombre: 'Evaluación',   modulo: 'Evaluación NT' },
  // ④ Etapa del módulo Seguimiento NT (en construcción): aún no tiene estados propios,
  // por eso en el indicador aparece como el paso siguiente a Evaluación.
  SEGUIMIENTO:  { orden: 4, nombre: 'Seguimiento',  modulo: 'Seguimiento NT' },
};

// Estado → etapa, etiqueta y clase del badge (en el orden del ciclo)
export const ESTADOS = {
  EN_CREACION:       { etapa: 'PROYECCION',   etiqueta: 'En proyección',          clase: 'bg-light text-dark border' },
  DEVUELTA:          { etapa: 'PROYECCION',   etiqueta: 'Devuelta',               clase: 'bg-danger' },
  REVISION_PSS:      { etapa: 'CONCERTACION', etiqueta: 'Enviada a concertación', clase: 'bg-warning text-dark' },
  CONCERTADA:        { etapa: 'CONCERTACION', etiqueta: 'En concertación',        clase: 'bg-info text-dark' },
  CONTRATO_ASIGNADO: { etapa: 'CONCERTACION', etiqueta: 'Contratada',             clase: 'bg-success' },
  EN_EVALUACION:     { etapa: 'EVALUACION',   etiqueta: 'En evaluación',          clase: 'bg-primary' },
  EVALUADA:          { etapa: 'EVALUACION',   etiqueta: 'Evaluada',               clase: 'bg-secondary' },
  // Fuera del ciclo (flujo IPS anterior / cierres administrativos)
  ENVIADO_IPS:       { etapa: null, etiqueta: 'Enviada a IPS', clase: 'bg-light text-dark border' },
  LIQUIDADA:         { etapa: null, etiqueta: 'Liquidada',     clase: 'bg-light text-dark border' },
  ANULADA:           { etapa: null, etiqueta: 'Anulada',       clase: 'bg-light text-dark border' },
};

// Estados en los que cada etapa puede MODIFICAR la NT (el backend aplica el mismo bloqueo)
export const EDITABLE_EN = {
  PROYECCION:   ['EN_CREACION', 'DEVUELTA'],
  CONCERTACION: ['REVISION_PSS', 'CONCERTADA'],
  EVALUACION:   ['EN_EVALUACION'],
};

export const etiquetaEstado = (e) => ESTADOS[e]?.etiqueta || e || '—';
export const etapaDe = (e) => ESTADOS[e]?.etapa || null;
// Estados del ciclo en orden (para filtros tipo <select>)
export const ESTADOS_CICLO = Object.keys(ESTADOS).filter(e => ESTADOS[e].etapa);
