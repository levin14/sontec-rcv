import { useState, useEffect, useCallback } from 'react';
import { listarUsuarios, crearUsuario, editarUsuario, listarRoles, crearRol, editarRol,
         permisosRol, guardarPermisos, listarPrestadores } from '../../api/admin';

const vacio = { id_rol: 2, tipo_usuario: 'EPS', nombre_usuario: '', nombre: '', apellido: '',
  email: '', id_prestador: '', cargo: '', telefono: '', activo: true, password: '' };

export default function Usuarios() {
  const [tab, setTab] = useState('usuarios');
  const [usuarios, setUsuarios] = useState([]);
  const [roles, setRoles] = useState([]);
  const [prestadores, setPrestadores] = useState([]);
  const [q, setQ] = useState('');
  const [modal, setModal] = useState(null);
  const [msg, setMsg] = useState('');
  // permisos
  const [rolSel, setRolSel] = useState(null);
  const [permisos, setPermisos] = useState([]);
  const [modalRol, setModalRol] = useState(null);   // modal 'Nuevo Rol'
  const [msgRol, setMsgRol] = useState('');

  const cargar = useCallback(() => { listarUsuarios(q).then(r => r.success && setUsuarios(r.data)); }, [q]);
  useEffect(() => { cargar(); }, [cargar]);
  useEffect(() => {
    listarRoles().then(r => r.success && setRoles(r.data));
    listarPrestadores().then(r => r.success && setPrestadores(r.data));
  }, []);

  function abrirPermisos(rol) {
    setRolSel(rol); permisosRol(rol.id).then(r => r.success && setPermisos(r.data));
  }
  function togglePerm(idx, campo) {
    setPermisos(ps => ps.map((p, i) => i === idx ? { ...p, [campo]: !p[campo] } : p));
  }
  async function salvarPermisos() {
    const r = await guardarPermisos(rolSel.id, permisos.map(p => ({
      id_modulo: p.id_modulo, ver: p.ver, crear: p.crear, editar: p.editar, eliminar: p.eliminar })));
    if (r.success) { alert('✅ Permisos actualizados.'); setRolSel(null); }
  }

  // Abre el modal para crear un nuevo rol
  function abrirModalNuevoRol() { setMsgRol(''); setModalRol({ nombre: '', descripcion: '' }); }
  function abrirModalEditarRol(r) { setMsgRol(''); setModalRol({ id: r.id, nombre: r.nombre, descripcion: r.descripcion || '' }); }

  async function guardarRol() {
    setMsgRol('');
    try {
      const r = modalRol.id ? await editarRol(modalRol.id, modalRol) : await crearRol(modalRol);
      if (r.success) { setModalRol(null); listarRoles().then(x => x.success && setRoles(x.data)); }
      else setMsgRol(r.message);
    } catch (e) { setMsgRol(e.response?.data?.message || e.message); }
  }

  async function guardar() {
    setMsg('');
    try {
      const r = modal.id ? await editarUsuario(modal.id, modal) : await crearUsuario(modal);
      if (r.success) { setModal(null); cargar(); } else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
  }
  const set = (k, v) => setModal(m => ({ ...m, [k]: v }));

  return (
    <div className="card p-3">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-users-gear me-2 text-secondary"></i>Usuarios y Roles</h5>
        {tab === 'usuarios' && (
          <button className="btn btn-sm btn-success ms-auto" onClick={() => { setMsg(''); setModal({ ...vacio }); }}>
            <i className="fas fa-plus me-1"></i>Nuevo Usuario</button>)}
        {tab === 'roles' && (
          <button className="btn btn-sm btn-success ms-auto" onClick={abrirModalNuevoRol}>
            <i className="fas fa-plus me-1"></i>Nuevo Rol</button>)}
      </div>

      <ul className="nav nav-tabs mb-2">
        <li className="nav-item"><button className={`nav-link ${tab==='usuarios'?'active':''}`} onClick={() => setTab('usuarios')}>Usuarios</button></li>
        <li className="nav-item"><button className={`nav-link ${tab==='roles'?'active':''}`} onClick={() => setTab('roles')}>Roles y permisos</button></li>
      </ul>

      {tab === 'usuarios' ? (
        <>
          <input className="form-control form-control-sm mb-2" style={{ maxWidth: 280 }}
                 placeholder="🔍 Buscar usuario…" value={q} onChange={e => setQ(e.target.value)} />
          <div className="tbl-scroll">
            <table className="table table-hover s-tbl" style={{ minWidth: 900 }}>
              <thead><tr><th>Usuario</th><th>Nombre</th><th>Email</th><th>Rol</th><th>Tipo</th><th>Prestador</th><th>Estado</th><th></th></tr></thead>
              <tbody>
                {usuarios.map(u => (
                  <tr key={u.id}>
                    <td><code>{u.nombre_usuario}</code></td>
                    <td>{u.nombre} {u.apellido}</td><td>{u.email}</td><td>{u.rol_nombre}</td>
                    <td>{u.tipo_usuario}</td><td>{u.prestador || '—'}</td>
                    <td>{u.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>}</td>
                    <td><button className="btn btn-xs btn-outline-primary" onClick={() => { setMsg(''); setModal({ ...u, password: '' }); }}><i className="fas fa-pen"></i></button></td>
                  </tr>
                ))}
                {usuarios.length === 0 && <tr><td colSpan={8} className="text-center py-4 text-muted">Sin usuarios</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="row g-2">
          <div className="col-md-4">
            <table className="table s-tbl">
              <thead><tr><th>Rol</th><th></th></tr></thead>
              <tbody>{roles.map(r => (
                <tr key={r.id}><td>{r.nombre}</td>
                  <td className="text-end">
                    <button className="btn btn-xs btn-outline-secondary me-1" title="Editar nombre" onClick={() => abrirModalEditarRol(r)}><i className="fas fa-pen"></i></button>
                    <button className="btn btn-xs btn-outline-primary" onClick={() => abrirPermisos(r)}>Permisos</button>
                  </td></tr>))}
              </tbody>
            </table>
          </div>
          <div className="col-md-8">
            {rolSel ? (
              <div className="card p-2">
                <strong className="mb-2">Permisos · {rolSel.nombre}</strong>
                <table className="table s-tbl">
                  <thead><tr><th>Módulo</th><th>Ver</th><th>Crear</th><th>Editar</th><th>Eliminar</th></tr></thead>
                  <tbody>{permisos.map((p, i) => (
                    <tr key={p.id_modulo}><td>{p.nombre}</td>
                      {['ver','crear','editar','eliminar'].map(c => (
                        <td key={c} className="text-center"><input type="checkbox" checked={!!p[c]} onChange={() => togglePerm(i, c)} /></td>))}
                    </tr>))}
                  </tbody>
                </table>
                <div className="text-end"><button className="btn btn-sm btn-success" onClick={salvarPermisos}>Guardar permisos</button></div>
              </div>
            ) : <div className="text-muted p-3">Selecciona un rol para editar sus permisos.</div>}
          </div>
        </div>
      )}

      {/* Modal usuario */}
      {modal && (
        <div className="modal-backdrop-sontec" onClick={() => setModal(null)}>
          <div className="modal-sontec lg" onClick={e => e.stopPropagation()}>
            <div className="modal-sontec-head">
              <strong><i className="fas fa-user-gear me-2 text-secondary"></i>{modal.id ? 'Editar' : 'Nuevo'} Usuario</strong>
              <button className="btn-close" onClick={() => setModal(null)}></button></div>
            <div className="modal-sontec-body">
              {msg && <div className="alert alert-danger py-2" style={{ fontSize: '.8rem' }}>
                <i className="fas fa-exclamation-triangle me-1"></i>{msg}</div>}
              <div className="sec-label">Datos de acceso</div>
              <div className="row g-2">
                <div className="col-md-4"><label className="form-label-xs">Usuario *</label>
                  <input className="form-control form-control-sm" value={modal.nombre_usuario} disabled={!!modal.id}
                         onChange={e => set('nombre_usuario', e.target.value)} /></div>
                <div className="col-md-4"><label className="form-label-xs">Nombre *</label>
                  <input className="form-control form-control-sm" value={modal.nombre} onChange={e => set('nombre', e.target.value)} /></div>
                <div className="col-md-4"><label className="form-label-xs">Apellido *</label>
                  <input className="form-control form-control-sm" value={modal.apellido} onChange={e => set('apellido', e.target.value)} /></div>
                <div className="col-md-6"><label className="form-label-xs">Email *</label>
                  <input className="form-control form-control-sm" value={modal.email} onChange={e => set('email', e.target.value)} /></div>
                <div className="col-12"><div className="sec-label mt-1">Rol y vínculo</div></div>
                <div className="col-md-3"><label className="form-label-xs">Rol *</label>
                  <select className="form-select form-select-sm" value={modal.id_rol} onChange={e => set('id_rol', Number(e.target.value))}>
                    {roles.map(r => <option key={r.id} value={r.id}>{r.nombre}</option>)}</select></div>
                <div className="col-md-3"><label className="form-label-xs">Tipo *</label>
                  <select className="form-select form-select-sm" value={modal.tipo_usuario} onChange={e => set('tipo_usuario', e.target.value)}>
                    <option>EPS</option><option>IPS</option></select></div>
                {modal.tipo_usuario === 'IPS' && (
                  <div className="col-md-6"><label className="form-label-xs">Prestador (IPS) *</label>
                    <select className="form-select form-select-sm" value={modal.id_prestador || ''} onChange={e => set('id_prestador', e.target.value)}>
                      <option value="">— Seleccionar —</option>
                      {prestadores.map(p => <option key={p.id} value={p.id}>{p.razon_social}</option>)}</select></div>)}
                <div className="col-md-4"><label className="form-label-xs">Cargo</label>
                  <input className="form-control form-control-sm" value={modal.cargo || ''} onChange={e => set('cargo', e.target.value)} /></div>
                <div className="col-md-4"><label className="form-label-xs">{modal.id ? 'Nueva contraseña (opcional)' : 'Contraseña *'}</label>
                  <input type="password" className="form-control form-control-sm" value={modal.password || ''}
                         placeholder={modal.id ? 'Dejar vacío para no cambiar' : 'Mín. 8, 1 mayúscula y 1 número'}
                         onChange={e => set('password', e.target.value)} />
                  <small className="text-muted" style={{ fontSize: '.64rem' }}>Mínimo 8 caracteres, una mayúscula y un número.</small></div>
                <div className="col-md-4"><label className="form-label-xs">Estado</label>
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

      {/* Modal Nuevo Rol */}
      {modalRol && (
        <div className="modal-backdrop-sontec" onClick={() => setModalRol(null)}>
          <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 460 }}>
            <div className="modal-sontec-head">
              <strong><i className="fas fa-user-shield me-2 text-secondary"></i>{modalRol.id ? 'Editar' : 'Nuevo'} Rol</strong>
              <button className="btn-close" onClick={() => setModalRol(null)}></button>
            </div>
            <div className="modal-sontec-body">
              {msgRol && <div className="alert alert-danger py-2" style={{ fontSize: '.8rem' }}>
                <i className="fas fa-exclamation-triangle me-1"></i>{msgRol}</div>}
              <div className="mb-2">
                <label className="form-label-xs">Nombre del rol *</label>
                <input className="form-control form-control-sm" value={modalRol.nombre}
                       placeholder="Ej: Auditor, Coordinador…"
                       onChange={e => setModalRol(m => ({ ...m, nombre: e.target.value }))} autoFocus />
              </div>
              <div>
                <label className="form-label-xs">Descripción</label>
                <input className="form-control form-control-sm" value={modalRol.descripcion}
                       onChange={e => setModalRol(m => ({ ...m, descripcion: e.target.value }))} />
              </div>
              <small className="text-muted" style={{ fontSize: '.64rem' }}>
                Tras crearlo, asigna sus permisos por módulo en esta misma pestaña.</small>
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setModalRol(null)}>Cancelar</button>
              <button className="btn btn-sm btn-success" onClick={guardarRol}>
                <i className="fas fa-floppy-disk me-1"></i>{modalRol.id ? 'Guardar' : 'Crear rol'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
