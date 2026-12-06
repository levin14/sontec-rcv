import { useState, useEffect, useCallback, useMemo } from 'react';
import { listarMedicamentosNT, agregarMedicamentoNT, catalogoMedicamentos } from '../../api/notas';
// Cálculo ÚNICO de medicamentos (fórmulas de la Plantilla 2027 V2, hoja NT_RCV)
import { calcularMedicamento } from '../../utils/calculoServicio';
// Botón de la fila (Eliminar / Excluir en Concertación / Restaurar / Deshacer), el mismo de servicios
import { AccionFila } from './TablaServiciosNT';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');

/** Encabezados de la tabla de medicamentos (mismas columnas que el bloque de medicamentos de la V2).
 *  Los comparte Nueva NT (FormNota) para que las dos tablas se vean igual. */
export function EncabezadosMedicamentos() {
  return (<>
    <th>Cód. CUM</th><th>Nombre</th><th>Principio Activo</th><th>Concentración</th><th>Vía</th>
    <th>F.Día</th><th>F.Mes</th><th>Pob.</th>
    <th title="J · Total medicamentos mensual = F.Mes × Pob.">Tot.Mes</th>
    <th title="K · Total medicamentos del período = Tot.Mes × Período">Tot.Período</th>
    <th title="L · Costo unitario">Costo U.</th>
    <th title="M · Costo mensual = Tot.Mes × Costo U.">Costo Mes</th>
    <th title="N · Costo del período = Tot.Período × Costo U. (suma al valor de la NT)">Costo Período</th>
  </>);
}

/**
 * Tabla "Medicamentos" de una NT (modo edición).
 * Agregar desde catálogo (se guarda al instante, con su modal). Editar población / costo unitario y
 * eliminar quedan PENDIENTES (la fila cambiada se resalta y la eliminada se tacha, con «Deshacer»)
 * y se guardan todos juntos con el botón «Guardar» de la NT (Editar NT, ① Proyección).
 *
 * eliminados: ids marcados para eliminar · cambios: { id: { poblacion, costo_unitario } }
 * onEliminar(id) / onRestaurar(id) / onCambio(id, campo, valor): los maneja la NT (FormNota)
 * onTotalMedicamentos(total): Σ costo del PERÍODO con los cambios pendientes (sin los eliminados), como
 *   el =SUM(N…) de la V2
 * periodo: meses con que se calcula (en Concertación, el que se simula con «Calcular»); si no se
 *   indica, el período guardado de la NT (lo envía el backend)
 * enConcertacion: solo se pueden EXCLUIR / RESTAURAR filas (sin «Agregar» ni edición de valores);
 *   la exclusión es local a Concertación y se aplica al «Guardar ajustes».
 * restaurar / onRestaurarExcluido(id, si): filas ya excluidas en Concertación que se vuelven a incluir.
 */
export default function TablaMedicamentosNT({ idNt, editable = true, onResumen, eliminados = [], cambios = {},
                                              onEliminar, onRestaurar, onCambio, onTotalMedicamentos,
                                              enConcertacion = false, restaurar = [], onRestaurarExcluido,
                                              periodo }) {
  const [items, setItems] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [fQ, setFQ] = useState('');
  const [modal, setModal] = useState(false);
  const [listo, setListo] = useState(false);   // ya se leyó la tabla al menos una vez
  const [periodoNt, setPeriodoNt] = useState(12);   // período guardado de la NT (lo envía el backend)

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

  // (Se quitaron guardarFila / borrar inmediatos: los cambios se guardan con «Guardar» de la NT)
  // Filas con los cambios pendientes aplicados (lo que se ve y lo que suma al Resumen NT)
  const filas = useMemo(() => items.map(m => ({ ...m, ...(cambios[m.id] || {}) })), [items, cambios]);
  // Fuera de la versión vigente: excluida en Concertación (sin marca de restaurar) o pendiente de quitar
  const fuera = useCallback((m) => (m.excluido_concertacion && !restaurar.includes(m.id)) || eliminados.includes(m.id),
    [eliminados, restaurar]);
  const editaValores = editable && !enConcertacion;   // población / costo unitario y «Agregar»: solo Proyección
  const periodoCalc = Number(periodo) || periodoNt;
  const calcular = useCallback((m) => calcularMedicamento({
    poblacion: m.poblacion, frecMensual: m.frec_mensual, costoUnitario: m.costo_unitario, periodo: periodoCalc,
  }), [periodoCalc]);
  // Σ Costo período de las filas vigentes = total de medicamentos de la NT (V2: =SUM(N…))
  const totalMedicamentos = useMemo(() => filas.reduce((a, m) => a + (fuera(m) ? 0 : calcular(m).costo_periodo), 0),
    [filas, fuera, calcular]);
  // Solo después de la primera lectura (antes informaría 0 y el Resumen NT parpadearía)
  const nFuera = filas.filter(fuera).length;
  useEffect(() => {
    if (listo) onTotalMedicamentos?.(totalMedicamentos, { vigentes: filas.length - nFuera, fuera: nFuera });
  }, [totalMedicamentos, listo, filas.length, nFuera, onTotalMedicamentos]);

  const vis = filas.map((m, i) => ({ ...m, _i: i })).filter(m =>
    !fQ || (`${m.codigo_cum}${m.nombre}${m.principio_activo}`).toLowerCase().includes(fQ.toLowerCase()));

  return (
    <div>
      <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
        <input className="form-control form-control-sm" placeholder="🔍 CUM, nombre, principio activo…"
               style={{ maxWidth: 280 }} value={fQ} onChange={e => setFQ(e.target.value)} />
        <button className="btn btn-xs btn-outline-secondary" onClick={() => setFQ('')}>Limpiar</button>
        {editaValores && (
          <button className="btn btn-xs btn-outline-info" onClick={() => setModal(true)}>
            <i className="fas fa-plus me-1"></i>Agregar medicamento
          </button>)}
        <span className="ms-auto small text-muted">{vis.length} filas</span>
      </div>

      {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
        <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

      <div className="tbl-scroll">
        <table className="table table-bordered s-tbl" style={{ minWidth: 1220 }}>
          <thead><tr>
            <EncabezadosMedicamentos />
            {editable && <th>Acc.</th>}
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={editable ? 14 : 13} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && vis.length === 0 && (
              <tr><td colSpan={editable ? 14 : 13} className="text-center py-4 text-muted">
                Sin medicamentos. Usa “Agregar medicamento”.</td></tr>)}
            {vis.map(m => {
              const c = calcular(m);
              const tachada = fuera(m);
              const cambiada = !!cambios[m.id] && !tachada;
              return (
                // Pendientes de «Guardar»: eliminada → tachada · cambiada → resaltada
                <tr key={m.id} className={cambiada ? 'table-warning' : undefined}
                    style={tachada ? { opacity: .45, textDecoration: 'line-through' } : undefined}
                    title={tachada ? 'Fuera de la NT: se elimina / excluye al guardar, o ya excluida en Concertación'
                                   : cambiada ? 'Cambio pendiente de guardar' : undefined}>
                  <td><code style={{ fontSize: '.67rem' }}>{m.codigo_cum}</code></td>
                  <td style={{ fontSize: '.67rem' }}>{m.nombre}</td>
                  <td style={{ fontSize: '.67rem' }}>{m.principio_activo || '—'}</td>
                  <td style={{ fontSize: '.67rem' }}>{m.concentracion || '—'}</td>
                  <td style={{ fontSize: '.67rem' }}>{m.via_administracion || '—'}</td>
                  <td className="text-center">{m.frec_diaria}</td>
                  <td className="text-center">{m.frec_mensual}</td>
                  <td>{editaValores && !tachada
                    ? <input type="number" min={0} value={m.poblacion}
                             onChange={e => onCambio?.(m.id, 'poblacion', e.target.value)} />
                    : m.poblacion}</td>
                  <td className="text-center">{Math.round(c.total_mensual)}</td>
                  <td className="text-center">{Math.round(c.total_periodo)}</td>
                  <td>{editaValores && !tachada
                    ? <input type="number" min={0} value={m.costo_unitario}
                             onChange={e => onCambio?.(m.id, 'costo_unitario', e.target.value)} />
                    : cop(m.costo_unitario)}</td>
                  <td className="tabular">{cop(c.costo_mensual)}</td>
                  <td style={{ fontWeight: 600, color: '#0d3b6e' }}>{cop(c.costo_periodo)}</td>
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
  const [pob, setPob] = useState(0);
  const [cu, setCu] = useState('');
  const [q, setQ] = useState('');
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    catalogoMedicamentos({ q: q || undefined, por_pagina: 300 }).then(r => r.success && setCat(r.data.data));
  }, [q]);

  const elegido = cat.find(c => String(c.id) === String(sel));
  useEffect(() => { if (elegido) setCu(elegido.costo_unitario_referencia ?? 0); }, [sel]); // eslint-disable-line

  async function agregar() {
    if (!sel) return;
    setGuardando(true);
    try {
      const r = await agregarMedicamentoNT(idNt, {
        id_catalogo: Number(sel), poblacion: Math.round(pob || 0),
        costo_unitario: cu === '' ? undefined : Math.round(cu),
      });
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
                {c.codigo_cum} — {c.nombre}{c.concentracion ? ' · ' + c.concentracion : ''}
              </option>))}
          </select>
          <div className="row g-2">
            <div className="col">
              <label className="form-label-xs">Población</label>
              <input type="number" min={0} className="form-control form-control-sm"
                     value={pob} onChange={e => setPob(e.target.value)} />
            </div>
            <div className="col">
              <label className="form-label-xs">Costo unitario (COP)</label>
              <input type="number" min={0} className="form-control form-control-sm"
                     value={cu} onChange={e => setCu(e.target.value)} />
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
