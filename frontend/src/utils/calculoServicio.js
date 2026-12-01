/**
 * Cálculo ÚNICO de un servicio/tecnología de la Nota Técnica en el frontend (fórmulas de la
 * plantilla NT_RCV). Es la réplica EXACTA de backend/app/services/calculo_servicio.py (mismas
 * reglas y redondeos; los valores de referencia están en backend/tests/test_calculo_servicio.py).
 * Lo usan: «Modificar Tecnologías» (Nuevo servicio), Nueva NT, la tabla de servicios de la NT
 * y «Asignar tarifa» de Concertación. Ningún otro archivo debe repetir la fórmula.
 *
 * Sea P = PERIODO (meses a contratar, 1 a 12):
 *   H  FRECUENCIA ANUAL        = P / meses del ciclo   (ANUAL → P / P = 1)
 *   I  FRECUENCIA MENSUAL      = H / P
 *   K  CUMPLIMIENTO ANUAL      = POBLACION × H × %      (% por defecto 100)
 *   L  CUMPLIMIENTO MENSUAL    = POBLACION × I
 *   N  COSTO TOTAL             = TARIFA × L × SERVICIOS HABILITADOS   (Excel =M*L*C)
 *   TOTAL servicios de la NT   = Σ N de las filas (Excel =SUM(N…)), SIN multiplicar por P
 *
 * Medicamentos (calcularMedicamento): J = frec. mensual × población, K = J × P,
 *   M COSTO MENSUAL = J × costo unitario (suma al valor de la NT, Excel =SUM(M…)), N = K × costo unitario.
 * VALOR NT = Σ N servicios + Σ M medicamentos.
 */

// Meses del ciclo de cada periodicidad (ANUAL = el período completo: una vez en el contrato)
export const CICLO_MESES = {
  MENSUAL: 1, BIMESTRAL: 2, TRIMESTRAL: 3, CUATRIMESTRAL: 4, SEMESTRAL: 6, ANUAL: null, BIENAL: 24,
  // ÚNICA VEZ: una sola vez en el período (H = 1, igual que ANUAL). Incluye los controles de
  // seguimiento «A LOS 3 MESES DE LA PRIMERA», «A LOS 2 MESES DE LA SEGUNDA»… (texto original)
  'UNICA VEZ': null,
};
/** Texto visible de cada periodicidad en los formularios */
export const ETIQUETA_PERIODICIDAD = { 'UNICA VEZ': 'ÚNICA VEZ' };
export const PERIODICIDADES = Object.keys(CICLO_MESES);
export const PERIODO_REFERENCIA = 12;          // el catálogo guarda las frecuencias para 12 meses
export const PCT_CUMPLIMIENTO_ANUAL = 100;     // % del cumplimiento anual esperado (parámetro)

const redondear = (v, dec) => Math.round(v * 10 ** dec) / 10 ** dec;
const noNeg = (v, def = 0) => { const n = Number(v); return Number.isFinite(n) && n > 0 ? n : (v === undefined || v === null || v === '' ? def : 0); };

/** « trimestral » → «TRIMESTRAL»; «Única  vez» → «UNICA VEZ» (sin tildes ni espacios sobrantes) */
export const normalizarPeriodicidad = (v) =>
  String(v ?? '').trim().replace(/\s+/g, ' ').toUpperCase().normalize('NFD').replace(/[̀-ͯ]/g, '');

/** «ÚNICA VEZ» o un control de seguimiento «A LOS n MESES DE …» (una vez en el período) */
export const esUnicaVez = (v) => {
  const n = normalizarPeriodicidad(v);
  return n === 'UNICA VEZ' || /^A LOS \d+ MESES? .+$/.test(n);
};
export const periodicidadValida = (v) => normalizarPeriodicidad(v) in CICLO_MESES || esUnicaVez(v);

/** [H, I] para el período. Período ≤ 0 → 1 (sin división por cero); ANUAL, ÚNICA VEZ o desconocida → H = 1. */
export function frecuencias(periodicidad, periodo) {
  const p = Math.max(1, Math.trunc(Number(periodo) || 0));
  const ciclo = CICLO_MESES[normalizarPeriodicidad(periodicidad)];
  const h = ciclo ? p / ciclo : 1;
  return [h, h / p];
}

/**
 * Calcula un servicio (orden: PERIODO → H → I → POBLACION → K → L → N).
 * Población 0 → cumplimientos y costo en 0. Devuelve los mismos campos que el backend.
 */
export function calcularServicio({ periodo, periodicidad, poblacion, tarifa,
                                   serviciosHabilitados = 1, pctCumplimiento = PCT_CUMPLIMIENTO_ANUAL }) {
  const p = Math.max(1, Math.trunc(Number(periodo) || 0));
  const j = noNeg(poblacion);
  const m = noNeg(tarifa);
  const c = noNeg(serviciosHabilitados, 1);
  const pct = noNeg(pctCumplimiento, PCT_CUMPLIMIENTO_ANUAL);
  const [h, i] = frecuencias(periodicidad, p);
  const k = j * h * pct / 100;
  const l = j * i;
  return {
    periodo: p,
    frec_anual: redondear(h, 6),
    frec_mensual: redondear(i, 6),
    cumplimiento_anual: redondear(k, 4),
    cumplimiento_mensual: redondear(l, 4),
    costo_total: Math.round(m * l * c),          // N = M × L × C (Excel =M*L*C): suma al valor de la NT
  };
}

/** Medicamento con las fórmulas de la plantilla (réplica de calcular_medicamento del backend). */
export function calcularMedicamento({ poblacion, frecMensual, costoUnitario, periodo = 12 }) {
  const p = Math.max(1, Math.trunc(Number(periodo) || 0));
  const j = noNeg(frecMensual) * noNeg(poblacion);
  const l = noNeg(costoUnitario);
  return {
    total_mensual: redondear(j, 4),              // J
    total_periodo: redondear(j * p, 4),          // K
    costo_mensual: Math.round(j * l),            // M: suma al valor de la NT
    costo_periodo: Math.round(j * p * l),        // N
  };
}

/** Frecuencias de referencia que guarda el catálogo (12 meses) */
export function frecuenciasReferencia(periodicidad) {
  const [h, i] = frecuencias(periodicidad, PERIODO_REFERENCIA);
  return [redondear(h, 6), redondear(i, 6)];
}
