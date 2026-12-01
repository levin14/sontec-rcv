import { useState, useEffect, useCallback } from 'react';
import {
  listarMedicamentosNT, agregarMedicamentoNT, editarMedicamentoNT,
  eliminarMedicamentoNT, catalogoMedicamentos,
} from '../../api/notas';
// Cálculo ÚNICO de medicamentos (fórmulas de la plantilla NT_RCV)
import { calcularMedicamento } from '../../utils/calculoServicio';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');

/**
 * Tabla "Medicamentos" de una NT (modo edición).
 * Agregar desde catálogo, editar población/costo unitario y eliminar; informa
 * el resumen de costos al padre tras cada cambio.
 */
export default function TablaMedicamentosNT({ idNt, editable = true, onResumen }) {
  const [items, setItems] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [fQ, setFQ] = useState('');
  const [modal, setModal] = useState(false);

  const cargar = useCallback(() => {
    setCargando(true); setError('');
    listarMedicamentosNT(idNt)
      .then(r => {
        if (r.success) { setItems(r.data.items || []); onResumen?.(r.data.resumen); }
        else setError(r.message || 'No se pudieron cargar los medicamentos.');
      })
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [idNt, onResumen]);
  useEffect(() => { cargar(); }, [cargar]);

  async function guardarFila(it) {
    const r = await editarMedicamentoNT(idNt, it.id, {
      poblacion: Math.round(it.poblacion || 0), costo_unitario: Math.round(it.costo_unitario || 0),
    });
    if (r.success) { onResumen?.(r.data); cargar(); }
  }
  async function borrar(it) {
    if (!window.confirm('¿Eliminar este medicamento de la NT?')) return;
    const r = await eliminarMedicamentoNT(idNt, it.id);
    if (r.success) { onResumen?.(r.data); cargar(); }
  }
  function setFila(i, campo, val) {
    setItems(xs => { const c = [...xs]; c[i] = { ...c[i], [campo]: Math.max(0, Number(val) || 0) }; return c; });
  }

  const vis = items.map((m, i) => ({ ...m, _i: i })).filter(m =>
    !fQ || (`${m.codigo_cum}${m.nombre}${m.principio_activo}`).toLowerCase().includes(fQ.toLowerCase()));

  return (
    <div>
      <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
        <input className="form-control form-control-sm" placeholder="🔍 CUM, nombre, principio activo…"
               style={{ maxWidth: 280 }} value={fQ} onChange={e => setFQ(e.target.value)} />
        <button className="btn btn-xs btn-outline-secondary" onClick={() => setFQ('')}>Limpiar</button>
        {editable && (
          <button className="btn btn-xs btn-outline-info" onClick={() => setModal(true)}>
            <i className="fas fa-plus me-1"></i>Agregar medicamento
          </button>)}
        <span className="ms-auto small text-muted">{vis.length} filas</span>
      </div>

      {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
        <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

      <div className="tbl-scroll">
        <table className="table table-bordered s-tbl" style={{ minWidth: 1020 }}>
          <thead><tr>
            <th>Cód. CUM</th><th>Nombre</th><th>Principio Activo</th><th>Concentración</th><th>Vía</th>
            {/* Tot.Mes = F.Mes × Pob. (J) · Costo Mes = Tot.Mes × Costo U. (M): suma al total de la NT, como el Excel */}
            <th>F.Día</th><th>F.Mes</th><th>Pob.</th><th>Tot.Mes</th><th>Costo U.</th><th>Costo Mes</th>
            {editable && <th>Acc.</th>}
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={editable ? 12 : 11} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && vis.length === 0 && (
              <tr><td colSpan={editable ? 12 : 11} className="text-center py-4 text-muted">
                Sin medicamentos. Usa “Agregar medicamento”.</td></tr>)}
            {vis.map(m => {
              const c = calcularMedicamento({ poblacion: m.poblacion, frecMensual: m.frec_mensual, costoUnitario: m.costo_unitario });
              return (
                <tr key={m.id}>
                  <td><code style={{ fontSize: '.67rem' }}>{m.codigo_cum}</code></td>
                  <td style={{ fontSize: '.67rem' }}>{m.nombre}</td>
                  <td style={{ fontSize: '.67rem' }}>{m.principio_activo || '—'}</td>
                  <td style={{ fontSize: '.67rem' }}>{m.concentracion || '—'}</td>
                  <td style={{ fontSize: '.67rem' }}>{m.via_administracion || '—'}</td>
                  <td className="text-center">{m.frec_diaria}</td>
                  <td className="text-center">{m.frec_mensual}</td>
                  <td>{editable
                    ? <input type="number" min={0} value={m.poblacion}
                             onChange={e => setFila(m._i, 'poblacion', e.target.value)} />
                    : m.poblacion}</td>
                  <td className="text-center">{Math.round(c.total_mensual)}</td>
                  <td>{editable
                    ? <input type="number" min={0} value={m.costo_unitario}
                             onChange={e => setFila(m._i, 'costo_unitario', e.target.value)} />
                    : cop(m.costo_unitario)}</td>
                  <td style={{ fontWeight: 600, color: '#0d3b6e' }}>{cop(c.costo_mensual)}</td>
                  {editable && (
                    <td className="text-nowrap">
                      <button className="btn btn-xs btn-outline-success me-1" title="Guardar" onClick={() => guardarFila(m)}>
                        <i className="fas fa-floppy-disk"></i></button>
                      <button className="btn btn-xs btn-outline-danger" title="Eliminar" onClick={() => borrar(m)}>
                        <i className="fas fa-trash"></i></button>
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
