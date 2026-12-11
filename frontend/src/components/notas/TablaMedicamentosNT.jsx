import { useState, useEffect, useCallback, useMemo } from 'react';
import { listarMedicamentosNT, agregarMedicamentoNT, catalogoMedicamentos,
         recalcularPoblacionMedicamentosNT } from '../../api/notas';
// Cálculo ÚNICO de medicamentos (fórmulas de la Plantilla 2027 V2, hoja NT_RCV)
import { calcularMedicamento, totalMedicamentos as sumarMedicamentos } from '../../utils/calculoServicio';
// Botón de la fila (Eliminar / Excluir en Concertación / Restaurar / Deshacer), el mismo de servicios
import { AccionFila } from './TablaServiciosNT';
// Ítems sin tarifa (costo unitario 0): marca de la celda y ayuda (Actualizar tarifas)
import { MarcaSinTarifa, sinTarifa as esSinTarifa, AYUDA_SIN_TARIFA } from './SinTarifa';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
// Costo unitario: en pesos, con sus decimales si los tiene (la plantilla trae p. ej. $51,8075)
const copDec = (n) => '$' + (Number(n) || 0).toLocaleString('es-CO', { maximumFractionDigits: 4 });
// Frecuencias y totales de unidades (pueden traer decimales)
const num = (n) => (Number(n) || 0).toLocaleString('es-CO', { maximumFractionDigits: 4 });
// Población: entero con separador de miles (p. ej. 1.250)
const entero = (n) => Math.round(Number(n) || 0).toLocaleString('es-CO');
const chico = { fontSize: '.67rem' };

/** Ayuda de la columna Población: se calcula desde la Base de Medicamentos cargada (no se edita a mano). */
export const AYUDA_POBLACION_MED = 'Registros de la base de medicamentos con este CUMS para el prestador '
  + '(código y razón social), departamento, municipio, régimen, zona y modalidad de la NT';
/** Ayuda de la columna Costo unitario: la NT nace en 0 y se asigna con «Actualizar tarifas»; no se edita en la NT. */
export const AYUDA_COSTO_MED = 'Costo unitario asignado con Modificar Tecnologías › Actualizar tarifas (la NT nace en 0)';

/** Columnas de la tabla de medicamentos: las 14 del bloque de medicamentos de la Plantilla 2027 V2
 *  (hoja NT_RCV, fila 594), en su orden: [título, fórmula (tooltip)]. */
export const COLUMNAS_MEDICAMENTOS = [
  ['Código CUMS'], ['Código ATC'], ['Principio activo'], ['Forma farmacéutica'], ['Concentración'],
  ['Vías de administración'], ['Frecuencia diaria'], ['Frecuencia mensual'], ['Población', AYUDA_POBLACION_MED],
  ['Total medicamentos mensual', 'J = Frecuencia mensual × Población'],
  ['Total medicamentos anual', 'K = Total mensual × meses del período del contrato'],
  ['Costo unitario', `L · ${AYUDA_COSTO_MED}`],
  ['Costo mensual', 'M = Total mensual × Costo unitario'],
  ['Costo anual', 'N = Total anual × Costo unitario (suma al valor de la NT)'],
];
// Ancho mínimo para las 14 columnas (con scroll horizontal en pantallas angostas)
export const ANCHO_TABLA_MEDICAMENTOS = 1560;

/** Encabezados de la tabla de medicamentos. Los comparte Nueva NT (FormNota) para que las tablas se
 *  vean igual en todas las pantallas. */
export function EncabezadosMedicamentos() {
  return (<>{COLUMNAS_MEDICAMENTOS.map(([t, f]) => (
    <th key={t} title={f}>{t}
      {t === 'Población' && <i className="fas fa-circle-info ms-1 text-muted" style={{ fontSize: '.65rem' }}></i>}
    </th>))}</>);
}

/** Avisos del cálculo de la población de medicamentos (CUMS de la base fuera del catálogo, CUMS
 *  repetidos en el catálogo). Lo usan Nueva NT y Editar NT. */
export function AvisosMedicamentos({ avisos }) {
  if (!avisos?.length) return null;
  return (
    <div className="alert alert-warning py-1 px-2 mb-2" style={{ fontSize: '.76rem' }}>
      {avisos.map((a, i) => <div key={i}><i className="fas fa-triangle-exclamation me-1"></i>{a}</div>)}
    </div>);
}

/** Las 14 celdas de un medicamento en el orden de la plantilla. c: resultado de calcularMedicamento.
 *  Todas son de solo lectura, en todos los módulos: POBLACION viene de la Base de Medicamentos y COSTO
 *  UNITARIO de «Actualizar tarifas» (0 = «Sin tarifa»). */
export function CeldasMedicamento({ m, c }) {
  return (<>
    <td><code style={chico}>{m.codigo_cum}</code></td>
    <td style={chico}>{m.codigo_atc || '—'}</td>
    <td style={chico}>{m.principio_activo || m.nombre || '—'}</td>
    <td style={chico}>{m.forma_farmaceutica || '—'}</td>
    <td style={chico}>{m.concentracion || '—'}</td>
    <td style={chico}>{m.via_administracion || '—'}</td>
    <td className="text-center">{num(m.frec_diaria)}</td>
    <td className="text-center">{num(m.frec_mensual)}</td>
    <td className="text-end tabular" title={AYUDA_POBLACION_MED}>{entero(m.poblacion)}</td>
    <td className="text-center">{num(c.total_mensual)}</td>
    <td className="text-center">{num(c.total_periodo)}</td>
    <td className="text-end tabular" title={AYUDA_COSTO_MED}>
      {esSinTarifa(m.costo_unitario) ? <MarcaSinTarifa /> : copDec(m.costo_unitario)}</td>
    <td className="tabular">{cop(c.costo_mensual)}</td>
    <td style={{ fontWeight: 600, color: c.costo_periodo > 0 ? '#0d3b6e' : '#6c757d' }}>{cop(c.costo_periodo)}</td>
  </>);
}

/**
 * Tabla "Medicamentos" de una NT (modo edición).
 * Agregar desde catálogo (se guarda al instante, con su modal). Eliminar queda PENDIENTE (la fila se
 * tacha, con «Deshacer») y se guarda con el botón «Guardar» de la NT (Editar NT, ① Proyección).
 * POBLACION y COSTO UNITARIO no se editan: la población viene de la Base de Medicamentos («Recalcular
 * población de medicamentos» la vuelve a contar, solo en ① Proyección) y el costo de «Actualizar tarifas»
 * (ningún recálculo lo cambia).
 *
 * eliminados: ids marcados para eliminar
 * onEliminar(id) / onRestaurar(id): los maneja la NT (FormNota)
 * onTotalMedicamentos(total): Σ costo del PERÍODO sin los eliminados / excluidos, como el =SUM(N…) de la V2
 * periodo: meses con que se calcula (en Concertación, el que se simula con «Calcular»); si no se
 *   indica, el período guardado de la NT (lo envía el backend)
 * enConcertacion: solo se pueden EXCLUIR / RESTAURAR filas (sin «Agregar» ni edición de valores);
 *   la exclusión es local a Concertación y se aplica al «Guardar ajustes».
 * restaurar / onRestaurarExcluido(id, si): filas ya excluidas en Concertación que se vuelven a incluir.
 */
export default function TablaMedicamentosNT({ idNt, editable = true, onResumen, eliminados = [],
                                              onEliminar, onRestaurar, onTotalMedicamentos,
                                              enConcertacion = false, restaurar = [], onRestaurarExcluido,
                                              periodo }) {
  const [items, setItems] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [fQ, setFQ] = useState('');
  const [modal, setModal] = useState(false);
  const [listo, setListo] = useState(false);   // ya se leyó la tabla al menos una vez
  const [periodoNt, setPeriodoNt] = useState(12);   // período guardado de la NT (lo envía el backend)
  const [recalculando, setRecalculando] = useState(false);
  const [avisos, setAvisos] = useState([]);         // avisos del último «Recalcular»

  const cargar = useCallback(() => {
    setCargando(true); setError('');
    listarMedicamentosNT(idNt)
      .then(r => {
        if (r.success) {
          setItems(r.data.items || []); setPeriodoNt(r.data.periodo_meses || 12); setListo(true);
          onResumen?.(r.data.resumen);
        }
        else setError(r.message || 'No se pudieron cargar los medicamentos.');
      })
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [idNt, onResumen]);
  useEffect(() => { cargar(); }, [cargar]);

  // (Se quitaron guardarFila / borrar inmediatos: eliminar se guarda con «Guardar» de la NT)
  const filas = items;
  // Fuera de la versión vigente: excluida en Concertación (sin marca de restaurar) o pendiente de quitar
  const fuera = useCallback((m) => (m.excluido_concertacion && !restaurar.includes(m.id)) || eliminados.includes(m.id),
    [eliminados, restaurar]);
  const editaFilas = editable && !enConcertacion;   // «Agregar» y «Recalcular»: solo Proyección

  // «Recalcular población de medicamentos»: vuelve a contar los registros de la Base de Medicamentos
  // para el prestador, departamento, municipio y modalidad de la NT y recalcula costos y totales (V2).
  // El costo unitario asignado con «Actualizar tarifas» se conserva.
  async function recalcularPoblacion() {
    if (!window.confirm('Se volverá a calcular la población de los medicamentos (Base de Medicamentos '
      + 'cargada: prestador, departamento, municipio y modalidad de la NT).\n\nEl costo unitario asignado '
      + 'con «Actualizar tarifas» no cambia.\n\n¿Desea continuar?')) return;
    setRecalculando(true); setError('');
    try {
      const r = await recalcularPoblacionMedicamentosNT(idNt);
      if (!r.success) { setError(r.message); return; }
      const d = r.data;
      setAvisos(d.advertencias || []);
      onResumen?.({ valor_total_servicios: d.valor_total_servicios,
                    valor_total_medicamentos: d.valor_total_medicamentos, valor_total: d.valor_total });
      cargar();
      window.alert(`✅ ${r.message}\n\n`
        + `• Registros de la base para la NT: ${num(d.registros_base)}\n`
        + `• Medicamentos con población: ${num(d.medicamentos_con_poblacion)}\n`
        + `• Filas actualizadas: ${num(d.actualizados)} · agregadas: ${num(d.agregados)}`
        + ((d.advertencias || []).length ? `\n\n⚠️ ${d.advertencias.join('\n⚠️ ')}` : ''));
    } catch (e) { setError(e.response?.data?.message || e.message); }
    finally { setRecalculando(false); }
  }
  const periodoCalc = Number(periodo) || periodoNt;
  const calcular = useCallback((m) => calcularMedicamento({
    poblacion: m.poblacion, frecMensual: m.frec_mensual, costoUnitario: m.costo_unitario, periodo: periodoCalc,
  }), [periodoCalc]);
  // Σ Costo anual (período) de las filas vigentes = total de medicamentos de la NT (V2: =SUM(N…)),
  // redondeado a pesos una sola vez, como en el backend
  const totalMedicamentos = useMemo(() => sumarMedicamentos(filas.filter(m => !fuera(m)).map(m => calcular(m).costo_periodo)),
    [filas, fuera, calcular]);
  // Solo después de la primera lectura (antes informaría 0 y el Resumen NT parpadearía)
  const nFuera = filas.filter(fuera).length;
  // Vigentes sin tarifa (costo unitario 0): para el contador de la NT y la barra
  const nSinTarifa = filas.filter(m => !fuera(m) && esSinTarifa(m.costo_unitario)).length;
  useEffect(() => {
    if (listo) onTotalMedicamentos?.(totalMedicamentos, { vigentes: filas.length - nFuera, fuera: nFuera, sinTarifa: nSinTarifa });
  }, [totalMedicamentos, listo, filas.length, nFuera, nSinTarifa, onTotalMedicamentos]);

  const vis = filas.map((m, i) => ({ ...m, _i: i })).filter(m =>
    !fQ || (`${m.codigo_cum}${m.codigo_atc || ''}${m.nombre}${m.principio_activo}`).toLowerCase().includes(fQ.toLowerCase()));

  return (
    <div>
      <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
        <input className="form-control form-control-sm" placeholder="🔍 CUM, ATC, principio activo…"
               style={{ maxWidth: 280 }} value={fQ} onChange={e => setFQ(e.target.value)} />
        <button className="btn btn-xs btn-outline-secondary" onClick={() => setFQ('')}>Limpiar</button>
        {editaFilas && (
          <button className="btn btn-xs btn-outline-info" onClick={() => setModal(true)}>
            <i className="fas fa-plus me-1"></i>Agregar medicamento
          </button>)}
        {editaFilas && (
          <button className="btn btn-xs btn-outline-primary" onClick={recalcularPoblacion} disabled={recalculando}
                  title={`Población: ${AYUDA_POBLACION_MED}. El costo unitario no cambia.`}>
            <i className={`fas fa-${recalculando ? 'spinner fa-spin' : 'calculator'} me-1`}></i>
            Recalcular población de medicamentos
          </button>)}
        {nSinTarifa > 0 && (
          <span className="small text-muted ms-auto" title={AYUDA_SIN_TARIFA}>
            <i className="fas fa-tag me-1"></i>{nSinTarifa.toLocaleString('es-CO')} sin tarifa</span>)}
        <span className={`${nSinTarifa > 0 ? '' : 'ms-auto '}small text-muted`}>{vis.length} filas</span>
      </div>

      {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
        <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}
      <AvisosMedicamentos avisos={avisos} />

      {/* Alto FIJO (tabla-scroll, el mismo en todas las tablas) y scroll horizontal para las 14 columnas */}
      <div className="tbl-scroll tabla-scroll">
        <table className="table table-bordered s-tbl" style={{ minWidth: ANCHO_TABLA_MEDICAMENTOS }}>
          <thead><tr>
            <EncabezadosMedicamentos />
            {editable && <th>Acc.</th>}
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={editable ? 15 : 14} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && vis.length === 0 && (
              <tr><td colSpan={editable ? 15 : 14} className="text-center py-4 text-muted">
                Sin medicamentos. Usa “Agregar medicamento”.</td></tr>)}
            {vis.map(m => {
              const c = calcular(m);
              const tachada = fuera(m);
              return (
                // Pendiente de «Guardar»: eliminada → tachada
                <tr key={m.id}
                    style={tachada ? { opacity: .45, textDecoration: 'line-through' } : undefined}
                    title={tachada ? 'Fuera de la NT: se elimina / excluye al guardar, o ya excluida en Concertación'
                                   : undefined}>
                  {/* Las 14 columnas de la plantilla, todas de solo lectura */}
                  <CeldasMedicamento m={m} c={c} />
                  {editable && (
                    <td className="text-nowrap">
                      {/* Proyección: Eliminar (al «Guardar») · Concertación: Excluir / Restaurar (al
                          «Guardar ajustes», solo en Concertación) · Deshacer quita la marca pendiente */}
                      <AccionFila s={m} enConcertacion={enConcertacion} eliminados={eliminados} restaurar={restaurar}
                                  onEliminar={onEliminar} onRestaurar={onRestaurar} onRestaurarExcluido={onRestaurarExcluido} />
                    </td>)}
                </tr>);
            })}
          </tbody>
        </table>
      </div>

      {modal && <ModalAgregarMedicamento idNt={idNt} onCerrar={() => setModal(false)}
                   onAgregado={(res) => { setModal(false); onResumen?.(res); cargar(); }} />}
    </div>
  );
}

/** Modal para agregar un medicamento desde el catálogo nt_cv_catalogo_medicamentos. */
function ModalAgregarMedicamento({ idNt, onCerrar, onAgregado }) {
  const [cat, setCat] = useState([]);
  const [sel, setSel] = useState('');
  const [q, setQ] = useState('');
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    catalogoMedicamentos({ q: q || undefined, por_pagina: 300 }).then(r => r.success && setCat(r.data.data));
  }, [q]);

  const elegido = cat.find(c => String(c.id) === String(sel));

  async function agregar() {
    if (!sel) return;
    setGuardando(true);
    try {
      // Solo el medicamento: el backend calcula la población (Base de Medicamentos); entra sin tarifa (costo 0)
      const r = await agregarMedicamentoNT(idNt, { id_catalogo: Number(sel) });
      if (r.success) onAgregado(r.data);
    } finally { setGuardando(false); }
  }

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 680 }}>
        <div className="modal-sontec-head">
          <strong><i className="fas fa-pills me-2"></i>Agregar Medicamento</strong>
          <button className="btn-close" onClick={onCerrar}></button>
        </div>
        <div className="modal-sontec-body">
          <label className="form-label-xs">Buscar en el catálogo</label>
          <input className="form-control form-control-sm mb-2" placeholder="🔍 CUM, nombre, principio activo…"
                 value={q} onChange={e => setQ(e.target.value)} />
          <label className="form-label-xs">Medicamento</label>
          <select className="form-select form-select-sm mb-2" value={sel} onChange={e => setSel(e.target.value)}>
            <option value="">— Seleccionar del catálogo —</option>
            {cat.map(c => (
              <option key={c.id} value={c.id}>
                {c.codigo_cum}{c.codigo_atc ? ' (' + c.codigo_atc + ')' : ''} — {c.nombre}{c.concentracion ? ' · ' + c.concentracion : ''}
              </option>))}
          </select>
          <div className="row g-2">
            <div className="col">
              <label className="form-label-xs">Población</label>
              {/* Solo lectura: se calcula al agregar, desde la Base de Medicamentos */}
              <div className="form-control form-control-sm bg-light text-muted" title={AYUDA_POBLACION_MED}>
                Calculada desde la base de medicamentos</div>
            </div>
            <div className="col">
              <label className="form-label-xs">Costo unitario (COP)</label>
              {/* Solo lectura: entra en 0 y se asigna con «Actualizar tarifas» */}
              <div className="form-control form-control-sm bg-light text-muted" title={AYUDA_SIN_TARIFA}>
                <i className="fas fa-tag me-1"></i>Sin tarifa ($0)</div>
            </div>
          </div>
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-success" disabled={!sel || guardando} onClick={agregar}>
            <i className="fas fa-check me-1"></i>Agregar
          </button>
        </div>
      </div>
    </div>
  );
}
