import { useState, useEffect, useCallback } from 'react';
import {
  listarServicios, crearServicio, editarServicio,
  listarMedicamentos, crearMedicamento, editarMedicamento, eliminarCatalogo,
} from '../../api/catalogos';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const PATOLOGIAS = ['DM', 'HTA', 'MIXTOS'];
const ESTADIOS = ['1y2', '2', '3A', '3B', '4', '5', 'SIN ESTADIO'];

const svcVacio = {
  patologia: 'DM', estadio: '1y2', codigo_cups: '', descripcion: '', servicios_habilitados: 1,
  agrupador: '', desc_agrupador: '', frec_gpc: '', frec_anual: 1, frec_mensual: 0.083333,
  tarifa_referencia: 0, activo: true,
};
const medVacio = {
  codigo_cum: '', nombre: '', forma_farmaceutica: '', principio_activo: '', concentracion: '',
  via_administracion: '', frec_diaria: 1, frec_mensual: 30, costo_unitario_referencia: 0, activo: true,
};

// Módulo "Modificar Tecnologías": catálogos de servicios y medicamentos.
export default function Catalogos() {
  const [tab, setTab] = useState('svc');
  const [q, setQ] = useState('');
  const [fAct, setFAct] = useState('');
  const [data, setData] = useState({ data: [], total: 0, pagina: 1, paginas: 1 });
  const [pagina, setPagina] = useState(1);
  const [modal, setModal] = useState(null);   // objeto en edición (o nuevo), o null
  const [msg, setMsg] = useState('');

  const cargar = useCallback(() => {
    const params = { pagina, por_pagina: 25 };
    if (q) params.q = q;
    if (fAct) params.activo = fAct;
    const fn = tab === 'svc' ? listarServicios : listarMedicamentos;
    fn(params).then(r => r.success && setData(r.data));
  }, [tab, q, fAct, pagina]);
  useEffect(() => { cargar(); }, [cargar]);
  useEffect(() => { setPagina(1); }, [tab]);

  function nuevo() { setModal(tab === 'svc' ? { ...svcVacio } : { ...medVacio }); }
  function editar(row) { setModal({ ...row }); }

  async function guardar() {
    setMsg('');
    try {
      let r;
      if (tab === 'svc') r = modal.id ? await editarServicio(modal.id, modal) : await crearServicio(modal);
      else               r = modal.id ? await editarMedicamento(modal.id, modal) : await crearMedicamento(modal);
      if (r.success) { setModal(null); cargar(); }
      else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
  }

  async function eliminar(row) {
    const et = tab === 'svc' ? row.codigo_cups : row.codigo_cum;
    if (row.en_uso > 0) {
      if (!confirm(`"${et}" está en uso en ${row.en_uso} NT. Se INACTIVARÁ (no se borra) para no afectarlas. ¿Continuar?`)) return;
    } else if (!confirm(`¿Eliminar definitivamente "${et}"? No está en uso.`)) return;
    try { const r = await eliminarCatalogo(tab, row.id); if (r.success) { alert('✅ ' + r.message); cargar(); } }
    catch (e) { alert(e.response?.data?.message || e.message); }
  }

  const set = (k, v) => setModal(m => ({ ...m, [k]: v }));

  return (
    <div className="card p-3">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-screwdriver-wrench me-2 text-secondary"></i>Modificar Tecnologías</h5>
        <button className="btn btn-sm btn-success ms-auto" onClick={nuevo}>
          <i className="fas fa-plus me-1"></i>{tab === 'svc' ? 'Nuevo Servicio' : 'Nuevo Medicamento'}
        </button>
      </div>

      {/* Pestañas */}
      <ul className="nav nav-tabs mb-2">
        <li className="nav-item"><button className={`nav-link ${tab==='svc'?'active':''}`} onClick={() => setTab('svc')}>Servicios y Tecnologías</button></li>
        <li className="nav-item"><button className={`nav-link ${tab==='med'?'active':''}`} onClick={() => setTab('med')}>Medicamentos</button></li>
      </ul>

      {/* Filtros */}
      <div className="d-flex gap-2 mb-2 flex-wrap">
        <input className="form-control form-control-sm" style={{ maxWidth: 260 }}
               placeholder="🔍 Buscar…" value={q} onChange={e => { setQ(e.target.value); setPagina(1); }} />
        <select className="form-select form-select-sm w-auto" value={fAct} onChange={e => setFAct(e.target.value)}>
          <option value="">Activos e inactivos</option>
          <option value="1">Solo activos</option>
          <option value="0">Solo inactivos</option>
        </select>
        <span className="ms-auto small text-muted align-self-center">{data.total} registros</span>
      </div>

      <div className="tbl-scroll">
        {tab === 'svc' ? (
          <table className="table table-hover s-tbl" style={{ minWidth: 1050 }}>
            <thead><tr>
              <th>ID</th><th>Pat.</th><th>Estadio</th><th>CUPS</th><th>Descripción</th>
              <th>F.Anual</th><th>Tarifa</th><th>Estado</th><th>Acciones</th>
            </tr></thead>
            <tbody>
              {data.data.length === 0 && <tr><td colSpan={9} className="text-center py-4 text-muted">Sin registros</td></tr>}
              {data.data.map(r => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td><span className="badge bg-secondary">{r.patologia}</span></td>
                  <td>{r.estadio}</td>
                  <td><code>{r.codigo_cups}</code></td>
                  <td title={r.descripcion} style={{ maxWidth: 300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.descripcion}</td>
                  <td className="text-center">{Number(r.frec_anual).toFixed(4)}</td>
                  <td className="text-end">{fmtCOP(r.tarifa_referencia)}</td>
                  <td>{r.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>}
                      {r.en_uso > 0 && <i className="fas fa-link ms-1 text-warning" title="En uso en NT"></i>}</td>
                  <td>
                    <button className="btn btn-xs btn-outline-primary me-1" onClick={() => editar(r)}><i className="fas fa-pen"></i></button>
                    <button className="btn btn-xs btn-outline-danger" onClick={() => eliminar(r)}><i className="fas fa-trash"></i></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <table className="table table-hover s-tbl" style={{ minWidth: 1050 }}>
            <thead><tr>
              <th>ID</th><th>CUM</th><th>Nombre</th><th>Principio Activo</th><th>Concentr.</th>
              <th>Vía</th><th>Costo U.</th><th>Estado</th><th>Acciones</th>
            </tr></thead>
            <tbody>
              {data.data.length === 0 && <tr><td colSpan={9} className="text-center py-4 text-muted">Sin registros</td></tr>}
              {data.data.map(r => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td><code>{r.codigo_cum}</code></td>
                  <td title={r.nombre} style={{ maxWidth: 240, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.nombre}</td>
                  <td>{r.principio_activo || '—'}</td>
                  <td>{r.concentracion || '—'}</td>
                  <td>{r.via_administracion || '—'}</td>
                  <td className="text-end">{fmtCOP(r.costo_unitario_referencia)}</td>
                  <td>{r.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>}
                      {r.en_uso > 0 && <i className="fas fa-link ms-1 text-warning" title="En uso en NT"></i>}</td>
                  <td>
                    <button className="btn btn-xs btn-outline-primary me-1" onClick={() => editar(r)}><i className="fas fa-pen"></i></button>
                    <button className="btn btn-xs btn-outline-danger" onClick={() => eliminar(r)}><i className="fas fa-trash"></i></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Paginación */}
      <div className="d-flex gap-1 mt-2 justify-content-end">
        <button className="btn btn-xs btn-outline-secondary" disabled={pagina <= 1} onClick={() => setPagina(p => p - 1)}>«</button>
        <span className="small align-self-center px-2">Pág. {data.pagina} / {data.paginas}</span>
        <button className="btn btn-xs btn-outline-secondary" disabled={pagina >= data.paginas} onClick={() => setPagina(p => p + 1)}>»</button>
      </div>

      {/* Modal crear/editar */}
      {modal && (
        <div className="modal-backdrop-sontec" onClick={() => setModal(null)}>
          <div className="modal-sontec" onClick={e => e.stopPropagation()}>
            <div className="modal-sontec-head">
              <strong>{modal.id ? 'Editar' : 'Nuevo'} {tab === 'svc' ? 'Servicio' : 'Medicamento'}</strong>
              <button className="btn-close" onClick={() => setModal(null)}></button>
            </div>
            <div className="modal-sontec-body">
              {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}
              {tab === 'svc' ? (
                <div className="row g-2">
                  <div className="col-md-3"><label className="form-label-xs">Patología *</label>
                    <select className="form-select form-select-sm" value={modal.patologia} onChange={e => set('patologia', e.target.value)}>
                      {PATOLOGIAS.map(x => <option key={x}>{x}</option>)}</select></div>
                  <div className="col-md-3"><label className="form-label-xs">Estadio *</label>
                    <select className="form-select form-select-sm" value={modal.estadio} onChange={e => set('estadio', e.target.value)}>
                      {ESTADIOS.map(x => <option key={x}>{x}</option>)}</select></div>
                  <div className="col-md-3"><label className="form-label-xs">CUPS *</label>
                    <input className="form-control form-control-sm" value={modal.codigo_cups} onChange={e => set('codigo_cups', e.target.value)} /></div>
                  <div className="col-md-3"><label className="form-label-xs">Estado</label>
                    <select className="form-select form-select-sm" value={modal.activo ? '1' : '0'} onChange={e => set('activo', e.target.value === '1')}>
                      <option value="1">Activo</option><option value="0">Inactivo</option></select></div>
                  <div className="col-12"><label className="form-label-xs">Descripción *</label>
                    <input className="form-control form-control-sm" value={modal.descripcion} onChange={e => set('descripcion', e.target.value)} /></div>
                  <div className="col-md-6"><label className="form-label-xs">Desc. Agrupador</label>
                    <input className="form-control form-control-sm" value={modal.desc_agrupador || ''} onChange={e => set('desc_agrupador', e.target.value)} /></div>
                  <div className="col-md-2"><label className="form-label-xs">Frec. Anual *</label>
                    <input type="number" step="0.000001" className="form-control form-control-sm" value={modal.frec_anual} onChange={e => set('frec_anual', e.target.value)} /></div>
                  <div className="col-md-2"><label className="form-label-xs">Frec. Mensual *</label>
                    <input type="number" step="0.000001" className="form-control form-control-sm" value={modal.frec_mensual} onChange={e => set('frec_mensual', e.target.value)} /></div>
                  <div className="col-md-2"><label className="form-label-xs">Tarifa *</label>
                    <input type="number" className="form-control form-control-sm" value={modal.tarifa_referencia} onChange={e => set('tarifa_referencia', e.target.value)} /></div>
                </div>
              ) : (
                <div className="row g-2">
                  <div className="col-md-4"><label className="form-label-xs">CUM/IUM *</label>
                    <input className="form-control form-control-sm" value={modal.codigo_cum} onChange={e => set('codigo_cum', e.target.value)} /></div>
                  <div className="col-md-8"><label className="form-label-xs">Nombre *</label>
                    <input className="form-control form-control-sm" value={modal.nombre} onChange={e => set('nombre', e.target.value)} /></div>
                  <div className="col-md-6"><label className="form-label-xs">Principio Activo</label>
                    <input className="form-control form-control-sm" value={modal.principio_activo || ''} onChange={e => set('principio_activo', e.target.value)} /></div>
                  <div className="col-md-3"><label className="form-label-xs">Concentración</label>
                    <input className="form-control form-control-sm" value={modal.concentracion || ''} onChange={e => set('concentracion', e.target.value)} /></div>
                  <div className="col-md-3"><label className="form-label-xs">Vía</label>
                    <input className="form-control form-control-sm" value={modal.via_administracion || ''} onChange={e => set('via_administracion', e.target.value)} /></div>
                  <div className="col-md-3"><label className="form-label-xs">Frec. Diaria *</label>
                    <input type="number" className="form-control form-control-sm" value={modal.frec_diaria} onChange={e => set('frec_diaria', e.target.value)} /></div>
                  <div className="col-md-3"><label className="form-label-xs">Frec. Mensual *</label>
                    <input type="number" className="form-control form-control-sm" value={modal.frec_mensual} onChange={e => set('frec_mensual', e.target.value)} /></div>
                  <div className="col-md-3"><label className="form-label-xs">Costo Unitario *</label>
                    <input type="number" className="form-control form-control-sm" value={modal.costo_unitario_referencia} onChange={e => set('costo_unitario_referencia', e.target.value)} /></div>
                  <div className="col-md-3"><label className="form-label-xs">Estado</label>
                    <select className="form-select form-select-sm" value={modal.activo ? '1' : '0'} onChange={e => set('activo', e.target.value === '1')}>
                      <option value="1">Activo</option><option value="0">Inactivo</option></select></div>
                </div>
              )}
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setModal(null)}>Cancelar</button>
              <button className="btn btn-sm btn-success" onClick={guardar}><i className="fas fa-floppy-disk me-1"></i>Guardar</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
