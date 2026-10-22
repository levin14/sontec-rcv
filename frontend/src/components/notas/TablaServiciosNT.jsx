import { useState, useEffect, useCallback } from 'react';
import {
  listarServiciosNT, agregarServicioNT, editarServicioNT, eliminarServicioNT, catalogoServicios,
} from '../../api/notas';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');

/**
 * Tabla "Servicios y Tecnologías" de una NT (modo edición).
 * Permite agregar (desde catálogo), editar población/tarifa y eliminar; tras
 * cada cambio informa el resumen de costos al padre (onResumen).
 */
export default function TablaServiciosNT({ idNt, editable = true, onResumen }) {
  const [items, setItems] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [fPat, setFPat] = useState('');
  const [fQ, setFQ] = useState('');
  const [modal, setModal] = useState(false);

  const cargar = useCallback(() => {
    setCargando(true); setError('');
    listarServiciosNT(idNt)
      .then(r => {
        if (r.success) { setItems(r.data.items || []); onResumen?.(r.data.resumen); }
        else setError(r.message || 'No se pudieron cargar los servicios.');
      })
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [idNt, onResumen]);
  useEffect(() => { cargar(); }, [cargar]);

  async function guardarFila(it) {
    const r = await editarServicioNT(idNt, it.id, {
      poblacion_esperada: Math.round(it.poblacion_esperada || 0),
      tarifa: Math.round(it.tarifa || 0),
    });
    if (r.success) { onResumen?.(r.data); cargar(); }
  }
  async function borrar(it) {
    if (!window.confirm('¿Eliminar este servicio de la NT?')) return;
    const r = await eliminarServicioNT(idNt, it.id);
    if (r.success) { onResumen?.(r.data); cargar(); }
  }
  function setFila(i, campo, val) {
    setItems(xs => { const c = [...xs]; c[i] = { ...c[i], [campo]: Math.max(0, Number(val) || 0) }; return c; });
  }

  // Filtro local de la tabla
  const vis = items.map((s, i) => ({ ...s, _i: i })).filter(s =>
    (!fPat || (s.patologia || '').toUpperCase() === fPat) &&
    (!fQ || (s.codigo_cups || '').toLowerCase().includes(fQ.toLowerCase())
         || (s.descripcion || '').toLowerCase().includes(fQ.toLowerCase())));

  return (
    <div>
      <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
        <select className="form-select form-select-sm w-auto" value={fPat} onChange={e => setFPat(e.target.value)}>
          <option value="">Todas las patologías</option>
          <option value="DM">DM</option><option value="HTA">HTA</option><option value="MIXTOS">MIXTOS</option>
        </select>
        <input className="form-control form-control-sm" placeholder="🔍 CUPS o descripción…"
               style={{ maxWidth: 220 }} value={fQ} onChange={e => setFQ(e.target.value)} />
        <button className="btn btn-xs btn-outline-secondary" onClick={() => { setFPat(''); setFQ(''); }}>Limpiar</button>
        {editable && (
          <button className="btn btn-xs btn-outline-info" onClick={() => setModal(true)}>
            <i className="fas fa-plus me-1"></i>Agregar tecnología
          </button>)}
        <span className="ms-auto small text-muted">{vis.length} filas</span>
      </div>

      {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
        <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

      <div className="tbl-scroll">
        <table className="table table-bordered s-tbl" style={{ minWidth: 1120 }}>
          <thead><tr>
            <th>PAT</th><th>ESTADIO</th><th>CUPS</th><th>Servicio / Tecnología</th><th>Agrupador</th>
            <th>Frec.GPC</th><th>F.Anual</th><th>F.Mens.</th><th>Pob.Esp.</th><th>Cum.An.</th><th>Cum.Me.</th>
            <th>Tarifa</th><th>Costo</th>{editable && <th>Acc.</th>}
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={editable ? 14 : 13} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && vis.length === 0 && (
              <tr><td colSpan={editable ? 14 : 13} className="text-center py-4 text-muted">
                Sin servicios. Usa “Agregar tecnología”.</td></tr>)}
            {vis.map(s => {
              const bc = s.patologia === 'DM' ? '#2980b9' : s.patologia === 'HTA' ? '#c0392b' : '#8e44ad';
              const cumAn = (s.poblacion_esperada || 0) * (Number(s.frec_anual) || 0);
              return (
                <tr key={s.id}>
                  <td><span className="badge" style={{ background: bc }}>{s.patologia}</span></td>
                  <td><span className="badge bg-secondary" style={{ fontSize: '.65rem' }}>{s.estadio}</span></td>
                  <td><code style={{ fontSize: '.67rem' }}>{s.codigo_cups}</code></td>
                  <td style={{ fontSize: '.67rem', minWidth: 200 }}>{s.descripcion}</td>
                  <td style={{ fontSize: '.65rem' }}>{s.desc_agrupador || ''}</td>
                  <td><span className="badge bg-light text-dark border" style={{ fontSize: '.64rem' }}>{s.frec_gpc || '—'}</span></td>
                  <td className="text-center">{Number(s.frec_anual).toFixed(2)}</td>
                  <td className="text-center">{Number(s.frec_mensual).toFixed(4)}</td>
                  <td>{editable
                    ? <input type="number" min={0} value={s.poblacion_esperada}
                             onChange={e => setFila(s._i, 'poblacion_esperada', e.target.value)} />
                    : s.poblacion_esperada}</td>
                  <td className="text-center">{cumAn.toFixed(2)}</td>
                  <td className="text-center">{(cumAn / 12).toFixed(4)}</td>
                  <td>{editable
                    ? <input type="number" min={0} value={s.tarifa}
                             onChange={e => setFila(s._i, 'tarifa', e.target.value)} />
                    : cop(s.tarifa)}</td>
                  <td style={{ fontWeight: 600, color: '#155724' }}>{cop(s.costo_total)}</td>
                  {editable && (
                    <td className="text-nowrap">
                      <button className="btn btn-xs btn-outline-success me-1" title="Guardar" onClick={() => guardarFila(s)}>
                        <i className="fas fa-floppy-disk"></i></button>
                      <button className="btn btn-xs btn-outline-danger" title="Eliminar" onClick={() => borrar(s)}>
                        <i className="fas fa-trash"></i></button>
                    </td>)}
                </tr>);
            })}
          </tbody>
        </table>
      </div>

      {modal && <ModalAgregarServicio idNt={idNt} onCerrar={() => setModal(false)}
                   onAgregado={(res) => { setModal(false); onResumen?.(res); cargar(); }} />}
    </div>
  );
}

/** Modal para agregar un servicio desde el catálogo nt_cv_catalogo_servicios. */
function ModalAgregarServicio({ idNt, onCerrar, onAgregado }) {
  const [cat, setCat] = useState([]);
  const [sel, setSel] = useState('');
  const [pob, setPob] = useState(0);
  const [tarifa, setTarifa] = useState('');
  const [q, setQ] = useState('');
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    catalogoServicios({ q: q || undefined, por_pagina: 300 }).then(r => r.success && setCat(r.data.data));
  }, [q]);

  const elegido = cat.find(c => String(c.id) === String(sel));
  useEffect(() => { if (elegido) setTarifa(elegido.tarifa_referencia ?? 0); }, [sel]); // eslint-disable-line

  async function agregar() {
    if (!sel) return;
    setGuardando(true);
    try {
      const r = await agregarServicioNT(idNt, {
        id_catalogo: Number(sel), poblacion_esperada: Math.round(pob || 0),
        tarifa: tarifa === '' ? undefined : Math.round(tarifa),
      });
      if (r.success) onAgregado(r.data);
    } finally { setGuardando(false); }
  }

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 680 }}>
        <div className="modal-sontec-head">
          <strong><i className="fas fa-stethoscope me-2"></i>Agregar Servicio / Tecnología</strong>
          <button className="btn-close" onClick={onCerrar}></button>
        </div>
        <div className="modal-sontec-body">
          <label className="form-label-xs">Buscar en el catálogo</label>
          <input className="form-control form-control-sm mb-2" placeholder="🔍 CUPS o descripción…"
                 value={q} onChange={e => setQ(e.target.value)} />
          <label className="form-label-xs">Servicio / Tecnología</label>
          <select className="form-select form-select-sm mb-2" value={sel} onChange={e => setSel(e.target.value)}>
            <option value="">— Seleccionar del catálogo —</option>
            {cat.map(c => (
              <option key={c.id} value={c.id}>
                {c.patologia} · {c.estadio} · {c.codigo_cups} — {c.descripcion}
              </option>))}
          </select>
          <div className="row g-2">
            <div className="col">
              <label className="form-label-xs">Población esperada</label>
              <input type="number" min={0} className="form-control form-control-sm"
                     value={pob} onChange={e => setPob(e.target.value)} />
            </div>
            <div className="col">
              <label className="form-label-xs">Tarifa (COP)</label>
              <input type="number" min={0} className="form-control form-control-sm"
                     value={tarifa} onChange={e => setTarifa(e.target.value)} />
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
