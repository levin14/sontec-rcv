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
  // ② Concertación: «Concertación» (antes «Enviada a concertación») y «Concertada» (contrato
  // asignado; unifica el antiguo «Contratada» / CONTRATO_ASIGNADO, que ya no existe)
  REVISION_PSS:      { etapa: 'CONCERTACION', etiqueta: 'Concertación',           clase: 'bg-warning text-dark' },
  CONCERTADA:        { etapa: 'CONCERTACION', etiqueta: 'Concertada',             clase: 'bg-success' },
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
  CONCERTACION: ['REVISION_PSS'],   // «Concertada» ya tiene contrato: queda bloqueada
  EVALUACION:   ['EN_EVALUACION'],
};

export const etiquetaEstado = (e) => ESTADOS[e]?.etiqueta || e || '—';
export const etapaDe = (e) => ESTADOS[e]?.etapa || null;
// ── LISTA CANÓNICA de estados para los FILTROS (fuente única; en el orden del ciclo) ──
// Valores reales de notas_tecnicas.estado (los que se envían al backend) con su etiqueta.
// ENVIADO_IPS, LIQUIDADA y ANULADA quedan fuera (no pertenecen al ciclo). Mismo criterio en
// backend/app/core/ciclo_nt.py (ESTADOS_CICLO / ESTADOS_FILTRO).
export const ESTADOS_CICLO = Object.keys(ESTADOS).filter(e => ESTADOS[e].etapa);
// Subconjunto de la lista canónica que muestra cada módulo (sin etiquetas ni valores propios)
export const ESTADOS_FILTRO = {
  notas: ESTADOS_CICLO,                                          // Notas Técnicas RCV
  concertacion: ESTADOS_CICLO.filter(e => e !== 'EN_CREACION'),  // bandeja: no llegan en proyección
  evaluacion: ['EN_EVALUACION'],                                 // Evaluación NT (solo pendientes)
  nt_evaluadas: ['EVALUADA'],                                    // NT Evaluadas (solo consulta)
  seguimiento: ESTADOS_CICLO,                                    // Seguimiento NT
};
