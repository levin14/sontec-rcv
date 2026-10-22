import { useState, useEffect, useCallback } from 'react';
import { listarPrestadores, crearPrestador, editarPrestador, geoDepartamentos, geoMunicipios } from '../../api/admin';

const vacio = { codigo_habilitacion: '', razon_social: '', nit: '', nivel_atencion: '',
  tipo: '', departamento: '', municipio: '', direccion: '', telefono: '', email: '', activo: true };

export default function Prestadores() {
  const [lista, setLista] = useState([]);
  const [q, setQ] = useState('');
  const [modal, setModal] = useState(null);
  const [msg, setMsg] = useState('');
  const [deptos, setDeptos] = useState([]);
  const [muns, setMuns] = useState([]);

  const cargar = useCallback(() => { listarPrestadores(q).then(r => r.success && setLista(r.data)); }, [q]);
  useEffect(() => { cargar(); }, [cargar]);
  useEffect(() => { geoDepartamentos().then(r => r.success && setDeptos(r.data)); }, []);
  // Al cambiar el departamento del modal, recargar sus municipios
  useEffect(() => {
    const d = modal?.departamento;
    if (d) geoMunicipios(d).then(r => r.success && setMuns(r.data));
    else setMuns([]);
  }, [modal?.departamento]);

  async function guardar() {
    setMsg('');
    try {
      const r = modal.id ? await editarPrestador(modal.id, modal) : await crearPrestador(modal);
      if (r.success) { setModal(null); cargar(); } else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
  }
  const set = (k, v) => setModal(m => ({ ...m, [k]: v }));
  // Cambiar departamento limpia el municipio seleccionado (relación dependiente)
  const setDepto = (v) => setModal(m => ({ ...m, departamento: v, municipio: '' }));

  return (
    <div className="card p-3">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-hospital me-2 text-secondary"></i>Prestadores (PSS)</h5>
        <button className="btn btn-sm btn-success ms-auto" onClick={() => { setMsg(''); setModal({ ...vacio }); }}>
          <i className="fas fa-plus me-1"></i>Nuevo Prestador</button>
      </div>
      <input className="form-control form-control-sm mb-2" style={{ maxWidth: 300 }}
             placeholder="🔍 Buscar por razón social, código o NIT…" value={q} onChange={e => setQ(e.target.value)} />
      <div className="tbl-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 900 }}>
          <thead><tr><th>Cód. Hab.</th><th>Razón Social</th><th>NIT</th><th>Departamento</th><th>Municipio</th><th>Estado</th><th></th></tr></thead>
          <tbody>
            {lista.map(p => (
              <tr key={p.id}>
                <td><code>{p.codigo_habilitacion}</code></td>
                <td style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.razon_social}</td>
                <td>{p.nit || '—'}</td><td>{p.departamento || '—'}</td><td>{p.municipio || '—'}</td>
                <td>{p.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>}</td>
                <td><button className="btn btn-xs btn-outline-primary" onClick={() => { setMsg(''); setModal({ ...p }); }}><i className="fas fa-pen"></i></button></td>
              </tr>
            ))}
            {lista.length === 0 && <tr><td colSpan={7} className="text-center py-4 text-muted">Sin prestadores</td></tr>}
          </tbody>
        </table>
      </div>

      {modal && (
        <div className="modal-backdrop-sontec" onClick={() => setModal(null)}>
          <div className="modal-sontec" onClick={e => e.stopPropagation()}>
            <div className="modal-sontec-head"><strong>{modal.id ? 'Editar' : 'Nuevo'} Prestador</strong>
              <button className="btn-close" onClick={() => setModal(null)}></button></div>
            <div className="modal-sontec-body">
              {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}
              <div className="row g-2">
                <div className="col-md-4"><label className="form-label-xs">Cód. Habilitación *</label>
                  <input className="form-control form-control-sm" value={modal.codigo_habilitacion} onChange={e => set('codigo_habilitacion', e.target.value)} /></div>
                <div className="col-md-8"><label className="form-label-xs">Razón Social *</label>
                  <input className="form-control form-control-sm" value={modal.razon_social} onChange={e => set('razon_social', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">NIT</label>
                  <input className="form-control form-control-sm" value={modal.nit || ''} onChange={e => set('nit', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">Nivel</label>
                  <input className="form-control form-control-sm" value={modal.nivel_atencion || ''} onChange={e => set('nivel_atencion', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">Departamento</label>
                  <select className="form-select form-select-sm" value={modal.departamento || ''} onChange={e => setDepto(e.target.value)}>
                    <option value="">— Seleccionar —</option>
                    {/* Conservar el valor actual aunque no esté en la lista (ej. al editar) */}
                    {modal.departamento && !deptos.includes(modal.departamento) && <option value={modal.departamento}>{modal.departamento}</option>}
                    {deptos.map(d => <option key={d} value={d}>{d}</option>)}
                  </select></div>
                <div className="col-md-3"><label className="form-label-xs">Municipio</label>
                  <select className="form-select form-select-sm" value={modal.municipio || ''} onChange={e => set('municipio', e.target.value)}
                          disabled={!modal.departamento}>
                    <option value="">{modal.departamento ? '— Seleccionar —' : '— Elija departamento —'}</option>
                    {modal.municipio && !muns.includes(modal.municipio) && <option value={modal.municipio}>{modal.municipio}</option>}
                    {muns.map(m => <option key={m} value={m}>{m}</option>)}
                  </select></div>
                <div className="col-md-6"><label className="form-label-xs">Dirección</label>
                  <input className="form-control form-control-sm" value={modal.direccion || ''} onChange={e => set('direccion', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">Teléfono</label>
                  <input className="form-control form-control-sm" value={modal.telefono || ''} onChange={e => set('telefono', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">Estado</label>
                  <select className="form-select form-select-sm" value={modal.activo ? '1' : '0'} onChange={e => set('activo', e.target.value === '1')}>
                    <option value="1">Activo</option><option value="0">Inactivo</option></select></div>
              </div>
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setModal(null)}>Cancelar</button>
              <button className="btn btn-sm btn-success" onClick={guardar}>Guardar</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
