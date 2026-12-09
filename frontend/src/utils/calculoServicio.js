/**
 * Cálculo ÚNICO de un servicio/tecnología de la Nota Técnica en el frontend
 * (Plantilla_Nota_Tecnica_2027_V2, hoja NT_RCV). Es la réplica EXACTA de
 * backend/app/services/calculo_servicio.py (mismas reglas y redondeos; los valores de referencia
 * están en backend/tests/test_calculo_servicio.py). Lo usan: «Modificar Tecnologías», Nueva NT,
 * Editar NT, la tabla de servicios de la NT y «Asignar tarifa» de Concertación.
 * Ningún otro archivo debe repetir la fórmula.
 *
 * PERIODO (P) = DATEDIF(inicio; fin + 1; "M") con fechas de contrato; si no, el período de la NT (≥ 1).
 *   K  FRECUENCIA DE USO            = MIN(P; REDONDEAR.MAS(P / divisor))
 *                                     divisor: MENSUAL 1, TRIMESTRAL 3, SEMESTRAL 6, ANUAL 12, BIENAL 24,
 *                                     «A LOS n MESES DE …» 12 (además BIMESTRAL 2 y CUATRIMESTRAL 4)
 *   L  N° INTERVENCIONES ANUAL      = K × POBLACION (I)
 *   M  N° INTERVENCIONES MENSUAL    = L / P
 *   N  VALOR UNITARIO               tarifa del catálogo por CUPS
 *   O  VALOR TOTAL                  = N × L            → total de servicios = Σ O
 * Medicamentos (bloque de la V2, fila 594: A CODIGO CUMS … N COSTO ANUAL):
 *   J = frec. mensual (H) × población (I), K = J × P ($C$14), M = J × costo unitario (L),
 *   N = K × costo unitario, SIN redondeo por fila → total de medicamentos = Σ N redondeado una vez
 * VALOR CONTRATADO = Σ O servicios + Σ N medicamentos.
 */

// Divisor (meses) de cada periodicidad en la FRECUENCIA DE USO
export const DIVISOR_MESES = {
  MENSUAL: 1, BIMESTRAL: 2, TRIMESTRAL: 3, CUATRIMESTRAL: 4, SEMESTRAL: 6, ANUAL: 12, BIENAL: 24,
  // ÚNICA VEZ y los controles «A LOS 3 MESES DE LA PRIMERA», «A LOS 2 MESES DE LA SEGUNDA»… → 12 (V2)
  'UNICA VEZ': 12,
};
export const DIVISOR_POR_DEFECTO = 12;           // periodicidad no reconocida → como ANUAL
/** Texto visible de cada periodicidad en los formularios */
export const ETIQUETA_PERIODICIDAD = { 'UNICA VEZ': 'ÚNICA VEZ' };
export const PERIODICIDADES = Object.keys(DIVISOR_MESES);
export const PERIODO_REFERENCIA = 12;            // el catálogo guarda las frecuencias para 12 meses
export const SEXOS = ['AMBOS', 'FEMENINO', 'MASCULINO'];   // columna D (SEXO) del catálogo

const redondear = (v, dec) => Math.round(v * 10 ** dec) / 10 ** dec;
const noNeg = (v) => { const n = Number(v); return Number.isFinite(n) && n > 0 ? n : 0; };

/** « trimestral » → «TRIMESTRAL»; «Única  vez» → «UNICA VEZ» (sin tildes ni espacios sobrantes) */
export const normalizarPeriodicidad = (v) =>
  String(v ?? '').trim().replace(/\s+/g, ' ').toUpperCase().normalize('NFD').replace(/[̀-ͯ]/g, '');

/** «ÚNICA VEZ» o un control de seguimiento «A LOS n MESES DE …» (divisor 12) */
export const esUnicaVez = (v) => {
  const n = normalizarPeriodicidad(v);
  return n === 'UNICA VEZ' || /^A LOS \d+ MESES? .+$/.test(n);
};
export const periodicidadValida = (v) => normalizarPeriodicidad(v) in DIVISOR_MESES || esUnicaVez(v);

/** Divisor de la periodicidad (12 si no se reconoce) */
export const divisorPeriodicidad = (v) => DIVISOR_MESES[normalizarPeriodicidad(v)] ?? DIVISOR_POR_DEFECTO;

/** PERIODO entero ≥ 1 (vacío, 0 o negativo → 1: nunca se divide por cero) */
export const periodoValido = (p) => Math.max(1, Math.trunc(Number(p) || 0));

/** PERIODO de la V2: DATEDIF(inicio; fin + 1; "M"). Fechas 'YYYY-MM-DD'. Sin fechas → null. */
export function periodoContrato(fechaInicio, fechaFin) {
  if (!fechaInicio || !fechaFin) return null;
  const [y1, m1, d1] = String(fechaInicio).slice(0, 10).split('-').map(Number);
  const [y2, m2, d2] = String(fechaFin).slice(0, 10).split('-').map(Number);
  const fin = new Date(Date.UTC(y2, m2 - 1, d2 + 1));         // fin + 1 día (Date.UTC ajusta el desborde)
  let meses = (fin.getUTCFullYear() - y1) * 12 + (fin.getUTCMonth() + 1 - m1);
  if (fin.getUTCDate() < d1) meses -= 1;                      // el último mes no está completo
  return Math.max(0, meses);
}

/** K = MIN(P; REDONDEAR.MAS(P / divisor)) */
export function frecuenciaUso(periodicidad, periodo) {
  const p = periodoValido(periodo);
  return Math.min(p, Math.ceil(p / divisorPeriodicidad(periodicidad)));
}

/**
 * Calcula una fila de servicios (orden: PERIODO → K → L → M → O). Población 0 → L, M y O en 0.
 * Devuelve los mismos campos que el backend.
 */
export function calcularServicio({ periodo, periodicidad, poblacion, valorUnitario }) {
  const p = periodoValido(periodo);
  const i = noNeg(poblacion);
  const n = noNeg(valorUnitario);
  const k = frecuenciaUso(periodicidad, p);
  const l = k * i;
  const o = Math.round(n * l);
  return {
    periodo: p,
    frecuencia_uso: k,                              // K
    intervenciones_anual: redondear(l, 4),          // L
    intervenciones_mensual: redondear(l / p, 4),    // M
    valor_unitario: Math.round(n),                  // N
    valor_total: o,                                 // O = N × L (suma al valor de la NT)
    frec_anual: k,
    frec_mensual: redondear(k / p, 6),
    costo_total: o,
  };
}

/** Medicamento con las fórmulas de la V2 (réplica de calcular_medicamento del backend).
 *  Como Excel, no se redondea por fila: M y N conservan los decimales del costo unitario (4 decimales,
 *  solo para quitar el ruido de la coma flotante). El total se redondea una vez: totalMedicamentos. */
export function calcularMedicamento({ poblacion, frecMensual, costoUnitario, periodo = 12 }) {
  const p = periodoValido(periodo);
  const j = noNeg(frecMensual) * noNeg(poblacion);
  const k = j * p;
  const l = noNeg(costoUnitario);
  return {
    total_mensual: redondear(j, 4),              // J = H × I
    total_periodo: redondear(k, 4),              // K = J × P
    costo_mensual: redondear(j * l, 4),          // M = J × L
    costo_periodo: redondear(k * l, 4),          // N = K × L: suma al valor de la NT
  };
}

/** Σ N (=SUM(N…) de la V2) redondeado a pesos UNA sola vez (réplica de total_medicamentos del backend). */
export function totalMedicamentos(costosPeriodo) {
  return Math.round(costosPeriodo.reduce((a, c) => a + (Number(c) || 0), 0));
}

/** Frecuencias de referencia que guarda el catálogo (12 meses): [K, K / 12] */
export function frecuenciasReferencia(periodicidad) {
  const k = frecuenciaUso(periodicidad, PERIODO_REFERENCIA);
  return [k, redondear(k / PERIODO_REFERENCIA, 6)];
}
