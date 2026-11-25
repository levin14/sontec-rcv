import { useState, useEffect, useCallback, useMemo } from 'react';
import { listarPrestadores, crearPrestador, editarPrestador } from '../../api/admin';
// Departamentos y municipios desde un JSON LOCAL del proyecto (sin consultas a internet)
import geoData from '../../data/departamentos_municipios.json';
import TotalFilas from '../../components/TotalFilas';

// 'nivel_atencion' se elimina del formulario (ya no se solicita ni se envía).
// 'zona' (Rural / Urbano) se incluye en el formulario.
const vacio = { codigo_habilitacion: '', razon_social: '', nit: '',
  tipo: '', departamento: '', municipio: '', direccion: '', telefono: '', email: '', zona: '', activo: true };

export default function Prestadores() {
  const [lista, setLista] = useState([]);
  const [q, setQ] = useState('');
  const [modal, setModal] = useState(null);
  const [msg, setMsg] = useState('');

  // Departamentos desde el JSON local (ordenados)
  const deptos = useMemo(
    () => (geoData.departamentos || []).map(d => d.nombre).sort((a, b) => a.localeCompare(b, 'es')),
    []);
  // Municipios del departamento seleccionado en el modal (dependiente, desde el JSON local)
  const muns = useMemo(() => {
    const d = (geoData.departamentos || []).find(
      x => x.nombre.toLowerCase() === (modal?.departamento || '').toLowerCase());
    return d ? [...d.municipios].sort((a, b) => a.localeCompare(b, 'es')) : [];
  }, [modal?.departamento]);

  const cargar = useCallback(() => { listarPrestadores(q).then(r => r.success && setLista(r.data)); }, [q]);
  useEffect(() => { cargar(); }, [cargar]);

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
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que deja la búsqueda
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        {/* Texto del módulo: "Prestadores" (antes "Prestadores (PSS)") */}
        <h5 className="fw-bold mb-0"><i className="fas fa-hospital me-2 text-secondary"></i>Prestadores</h5>
        <button className="btn btn-sm btn-success ms-auto" onClick={() => { setMsg(''); setModal({ ...vacio }); }}>
          <i className="fas fa-plus me-1"></i>Nuevo Prestador</button>
      </div>
      {/* Barra: búsqueda a la izquierda y total de filas a la derecha (como en las demás tablas) */}
      <div className="d-flex align-items-center gap-2 mb-2">
        <input className="form-control form-control-sm" style={{ maxWidth: 300 }}
               placeholder="🔍 Buscar por razón social, código o NIT…" value={q} onChange={e => setQ(e.target.value)} />
        {/* Total de prestadores mostrados (la lista ya llega filtrada por la búsqueda) */}
        <TotalFilas total={lista.length} />
      </div>
      {/* Alto FIJO (tabla-scroll): no depende del número de prestadores; scroll vertical interno y
          encabezado fijo. Ancho y scroll horizontal sin cambios. */}
      <div className="tbl-scroll tabla-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 900 }}>
          <thead><tr><th>Cód. Hab.</th><th>Razón Social</th><th>NIT</th><th>Departamento</th><th>Municipio</th><th>Estado</th><th></th></tr></thead>
          <tbody>
            {lista.map(p => (
              <tr key={p.id}>
                <td><code>{p.codigo_habilitacion}</code></td>
                <td style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.razon_social}</td>
                <td>{p.nit || '—'}</td><td>{p.departamento || '—'}</td><td>{p.municipio || '—'}</td>
                <td>{p.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>}</td>
                {/* Editar: abre el modal de edición en la MISMA pestaña */}
                <td><button className="btn btn-xs btn-outline-primary" title="Editar"
                            onClick={() => { setMsg(''); setModal({ ...p }); }}>
                  <i className="fas fa-pen"></i></button></td>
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
                <div className="col-md-4"><label className="form-label-xs">NIT</label>
                  <input className="form-control form-control-sm" value={modal.nit || ''} onChange={e => set('nit', e.target.value)} /></div>
                <div className="col-md-4"><label className="form-label-xs">Departamento</label>
                  {/* Departamentos desde el JSON local */}
                  <select className="form-select form-select-sm" value={modal.departamento || ''} onChange={e => setDepto(e.target.value)}>
                    <option value="">— Seleccionar —</option>
                    {/* Conservar el valor actual aunque no esté en la lista (ej. al editar) */}
                    {modal.departamento && !deptos.includes(modal.departamento) && <option value={modal.departamento}>{modal.departamento}</option>}
                    {deptos.map(d => <option key={d} value={d}>{d}</option>)}
                  </select></div>
                <div className="col-md-4"><label className="form-label-xs">Municipio</label>
                  {/* Municipios del departamento seleccionado (JSON local, dependiente) */}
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
                {/* Campo ZONA: Rural / Urbano (se precarga al editar porque el modal copia el prestador) */}
                <div className="col-md-3"><label className="form-label-xs">Zona</label>
                  <select className="form-select form-select-sm" value={modal.zona || ''} onChange={e => set('zona', e.target.value)}>
                    <option value="">— Seleccionar —</option>
                    <option value="Rural">Rural</option>
                    <option value="Urbano">Urbano</option>
                  </select></div>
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
