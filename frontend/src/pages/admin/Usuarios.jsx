import { useState, useEffect, useCallback, useMemo, Fragment } from 'react';
import { listarUsuarios, crearUsuario, editarUsuario, listarRoles, crearRol, editarRol,
         permisosRol, guardarPermisos, listarPrestadores } from '../../api/admin';
import { useAuth } from '../../context/AuthContext';
import TotalFilas from '../../components/TotalFilas';

// Sin rol por defecto: el rol debe elegirse explícitamente
const vacio = { id_rol: '', tipo_usuario: 'EPS', nombre_usuario: '', nombre: '', apellido: '',
  email: '', id_prestador: '', cargo: '', telefono: '', activo: true, password: '' };
const ACCIONES = [['ver', 'Ver'], ['crear', 'Crear'], ['editar', 'Editar'], ['eliminar', 'Eliminar']];
const ID_ADMIN = 1;   // el rol Administrador tiene acceso total (no depende de la tabla de permisos)

const fmtFecha = (v) => {
  if (!v) return null;
  const d = new Date(v);
  return isNaN(d) ? null : d.toLocaleString('es-CO', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
};
// Reglas de contraseña (las mismas que valida el backend)
const reglasPwd = (p) => [
  ['8+ caracteres', p.length >= 8], ['1 mayúscula', /[A-Z]/.test(p)], ['1 número', /[0-9]/.test(p)],
];

export default function Usuarios() {
  const { usuario: yo } = useAuth();
  const [tab, setTab] = useState('usuarios');
  const [usuarios, setUsuarios] = useState([]);
  const [roles, setRoles] = useState([]);
  const [prestadores, setPrestadores] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [aviso, setAviso] = useState(null);          // { tipo: 'success'|'danger', texto }
  // filtros de usuarios
  const [q, setQ] = useState('');
  const [qDeb, setQDeb] = useState('');
  const [fRol, setFRol] = useState('');
  const [fTipo, setFTipo] = useState('');
  const [fAct, setFAct] = useState('');
  // modal usuario
  const [modal, setModal] = useState(null);
  const [modalOrig, setModalOrig] = useState('');   // estado inicial, para detectar datos escritos
  const [msg, setMsg] = useState('');
  const [verPwd, setVerPwd] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [accesoRol, setAccesoRol] = useState(null);   // módulos a los que da acceso el rol elegido
  // roles y permisos
  const [rolSel, setRolSel] = useState(null);
  const [permisos, setPermisos] = useState([]);
  const [permisosOrig, setPermisosOrig] = useState('[]');
  const [modalRol, setModalRol] = useState(null);
  const [msgRol, setMsgRol] = useState('');

  function avisar(texto, tipo = 'success') {
    setAviso({ texto, tipo });
    setTimeout(() => setAviso(a => (a && a.texto === texto ? null : a)), 4000);
  }

  // Búsqueda con espera (no consulta en cada tecla)
  useEffect(() => { const t = setTimeout(() => setQDeb(q.trim()), 300); return () => clearTimeout(t); }, [q]);

  const cargar = useCallback(() => {
    const params = {};
    if (qDeb) params.q = qDeb;
    if (fRol) params.id_rol = fRol;
    if (fTipo) params.tipo = fTipo;
    if (fAct) params.activo = fAct;
    setCargando(true);
    listarUsuarios(params).then(r => r.success && setUsuarios(r.data)).finally(() => setCargando(false));
  }, [qDeb, fRol, fTipo, fAct]);
  useEffect(() => { cargar(); }, [cargar]);

  const cargarRoles = useCallback(() => listarRoles().then(r => r.success && setRoles(r.data)), []);
  useEffect(() => {
    cargarRoles();
    listarPrestadores().then(r => r.success && setPrestadores(r.data));
  }, [cargarRoles]);

  const hayFiltros = q || fRol || fTipo || fAct;
  function limpiarFiltros() { setQ(''); setFRol(''); setFTipo(''); setFAct(''); }

  // ─────────── Usuarios ───────────
  function abrirUsuario(u) {
    setMsg(''); setVerPwd(false);
    const inicial = u ? { ...u, password: '', telefono: u.telefono || '', cargo: u.cargo || '' } : { ...vacio };
    setModal(inicial); setModalOrig(JSON.stringify(inicial));
  }
  // Cerrar con X / Cancelar: si hay datos escritos, confirmar antes de descartarlos.
  // (El clic fuera de la ventana ya no la cierra.)
  function cerrarUsuario() {
    if (JSON.stringify(modal) !== modalOrig &&
        !window.confirm('Hay información sin guardar. ¿Cerrar y descartar los cambios?')) return;
    setModal(null);
  }
  const set = (k, v) => setModal(m => ({ ...m, [k]: v }));
  const esYo = modal?.id && modal.id === yo?.id;

  // Resumen de acceso del rol elegido en el formulario (para no asignar un rol equivocado)
  const rolModal = modal?.id_rol;
  useEffect(() => {
    if (!rolModal) { setAccesoRol(null); return; }
    if (Number(rolModal) === ID_ADMIN) { setAccesoRol('todo'); return; }
    permisosRol(rolModal).then(r => r.success && setAccesoRol(
      r.data.filter(p => p.ver).map(p => ({
        nombre: p.nombre,
        acciones: ACCIONES.filter(([c]) => p[c]).map(([, t]) => t).join(', '),
      }))));
  }, [rolModal]);

  async function guardar() {
    setMsg(''); setGuardando(true);
    try {
      const datos = { ...modal, id_prestador: modal.tipo_usuario === 'IPS' ? modal.id_prestador : null };
      const r = modal.id ? await editarUsuario(modal.id, datos) : await crearUsuario(datos);
      if (r.success) {
        avisar(modal.id ? `Usuario "${modal.nombre_usuario}" actualizado.` : `Usuario "${modal.nombre_usuario}" creado.`);
        setModal(null); cargar(); cargarRoles();
      } else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setGuardando(false); }
  }

  // ─────────── Roles ───────────
  const hayCambios = useMemo(() => JSON.stringify(permisos) !== permisosOrig, [permisos, permisosOrig]);
  const esAdminSel = rolSel?.id === ID_ADMIN;

  function abrirPermisos(rol) {
    if (rolSel?.id === rol.id) return;
    if (hayCambios && !window.confirm('Hay cambios de permisos sin guardar. ¿Descartarlos?')) return;
    setRolSel(rol);
    permisosRol(rol.id).then(r => {
      if (r.success) { setPermisos(r.data); setPermisosOrig(JSON.stringify(r.data)); }
    });
  }
  // ¿La acción aplica al módulo? (ej. "Descargar plantilla" solo tiene "Ver")
  const aplica = (p, campo) => String(p.acciones || 'ver,crear,editar,eliminar').split(',').includes(campo);
  // Marcar crear/editar/eliminar activa "ver"; quitar "ver" quita las demás
  function aplicar(p, campo, valor) {
    if (!aplica(p, campo)) return p;
    const n = { ...p, [campo]: valor };
    if (campo === 'ver' && !valor) { n.crear = n.editar = n.eliminar = false; }
    if (campo !== 'ver' && valor) n.ver = true;
    return n;
  }
  const filaCompleta = (p) => ACCIONES.every(([c]) => !aplica(p, c) || p[c]);
  const togglePerm = (idx, campo) => setPermisos(ps => ps.map((p, i) => (i === idx ? aplicar(p, campo, !p[campo]) : p)));
  const toggleFila = (idx) => setPermisos(ps => ps.map((p, i) => {
    if (i !== idx) return p;
    const v = !filaCompleta(p);
    const n = { ...p };
    ACCIONES.forEach(([c]) => { if (aplica(p, c)) n[c] = v; });
    return n;
  }));
  const toggleColumna = (campo) => setPermisos(ps => {
    const todo = ps.filter(p => aplica(p, campo)).every(p => p[campo]);
    return ps.map(p => aplicar(p, campo, !todo));
  });

  async function salvarPermisos() {
    try {
      const r = await guardarPermisos(rolSel.id, permisos.map(p => ({
        id_modulo: p.id_modulo, ver: p.ver, crear: p.crear, editar: p.editar, eliminar: p.eliminar })));
      if (r.success) { setPermisosOrig(JSON.stringify(permisos)); avisar(`Permisos de "${rolSel.nombre}" guardados.`); }
      else avisar(r.message, 'danger');
    } catch (e) { avisar(e.response?.data?.message || e.message, 'danger'); }
  }

  function abrirModalRol(r) {
    setMsgRol('');
    setModalRol(r ? { id: r.id, nombre: r.nombre, descripcion: r.descripcion || '' } : { nombre: '', descripcion: '' });
  }
  async function guardarRol() {
    setMsgRol('');
    try {
      const r = modalRol.id ? await editarRol(modalRol.id, modalRol) : await crearRol(modalRol);
      if (r.success) {
        avisar(modalRol.id ? 'Rol actualizado.' : `Rol "${modalRol.nombre}" creado. Asígnale sus permisos.`);
        setModalRol(null); cargarRoles();
        if (rolSel && modalRol.id === rolSel.id) setRolSel(s => ({ ...s, nombre: modalRol.nombre, descripcion: modalRol.descripcion }));
      } else setMsgRol(r.message);
    } catch (e) { setMsgRol(e.response?.data?.message || e.message); }
  }

  return (
    // card-tabla solo en la pestaña Usuarios (la tabla ocupa el espacio que dejan los filtros).
    // En «Roles y permisos» la tarjeta crece con su contenido (matriz de permisos más alta que la pantalla).
    <div className={`card p-3${tab === 'usuarios' ? ' card-tabla' : ''}`}>
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-users-gear me-2 text-secondary"></i>Usuarios y Roles</h5>
        {tab === 'usuarios' && (
          <button className="btn btn-sm btn-success ms-auto" onClick={() => abrirUsuario(null)}>
            <i className="fas fa-plus me-1"></i>Nuevo Usuario</button>)}
        {tab === 'roles' && (
          <button className="btn btn-sm btn-success ms-auto" onClick={() => abrirModalRol(null)}>
            <i className="fas fa-plus me-1"></i>Nuevo Rol</button>)}
      </div>

      {aviso && (
        <div className={`alert alert-${aviso.tipo} py-2 d-flex align-items-center`} style={{ fontSize: '.8rem' }}>
          <i className={`fas ${aviso.tipo === 'success' ? 'fa-circle-check' : 'fa-triangle-exclamation'} me-2`}></i>
          {aviso.texto}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso(null)}></button>
        </div>
      )}

      <ul className="nav nav-tabs mb-2">
        <li className="nav-item"><button className={`nav-link ${tab === 'usuarios' ? 'active' : ''}`} onClick={() => setTab('usuarios')}>
          Usuarios</button></li>
        <li className="nav-item"><button className={`nav-link ${tab === 'roles' ? 'active' : ''}`} onClick={() => setTab('roles')}>
          Roles y permisos <span className="text-muted" style={{ fontSize: '.7rem' }}>({roles.length})</span></button></li>
      </ul>

      {tab === 'usuarios' ? (
        <>
          {/* Filtros */}
          <div className="d-flex gap-2 mb-2 flex-wrap align-items-center">
            <input className="form-control form-control-sm" style={{ maxWidth: 260 }}
                   placeholder="🔍 Usuario, nombre o email…" value={q} onChange={e => setQ(e.target.value)} />
            <select className="form-select form-select-sm w-auto" value={fRol} onChange={e => setFRol(e.target.value)}>
              <option value="">Rol: todos</option>
              {roles.map(r => <option key={r.id} value={r.id}>{r.nombre}</option>)}
            </select>
            <select className="form-select form-select-sm w-auto" value={fTipo} onChange={e => setFTipo(e.target.value)}>
              <option value="">Tipo: todos</option><option>EPS</option><option>IPS</option>
            </select>
            <select className="form-select form-select-sm w-auto" value={fAct} onChange={e => setFAct(e.target.value)}>
              <option value="">Activos e inactivos</option>
              <option value="1">Solo activos</option><option value="0">Solo inactivos</option>
            </select>
            {hayFiltros && <button className="btn btn-sm btn-outline-secondary" onClick={limpiarFiltros}>
              <i className="fas fa-eraser me-1"></i>Limpiar</button>}
            {/* Total de usuarios mostrados (la lista ya llega filtrada por búsqueda, rol, tipo y estado) */}
            <TotalFilas total={usuarios.length} cargando={cargando} />
          </div>

          {/* Alto FIJO (tabla-scroll): no depende del número de usuarios; scroll vertical interno y
              encabezado fijo. Ancho y scroll horizontal sin cambios. Mismo alto que todas las tablas. */}
          <div className="tbl-scroll tabla-scroll">
            <table className="table table-hover s-tbl" style={{ minWidth: 1000 }}>
              <thead><tr>
                <th>Usuario</th><th>Nombre</th><th>Email</th><th>Rol</th><th>Tipo</th>
                <th>Prestador</th><th>Último acceso</th><th>Estado</th><th></th>
              </tr></thead>
              <tbody>
                {usuarios.map(u => (
                  <tr key={u.id} className={u.activo ? '' : 'text-muted'}>
                    <td className="text-nowrap"><code>{u.nombre_usuario}</code>
                      {u.id === yo?.id && <span className="badge bg-light text-dark border ms-1" style={{ fontSize: '.6rem' }}>tú</span>}</td>
                    <td>{[u.nombre, u.apellido].filter(Boolean).join(' ')}
                      {u.cargo && <div className="text-muted" style={{ fontSize: '.65rem' }}>{u.cargo}</div>}</td>
                    <td>{u.email}</td>
                    <td className="text-nowrap">{u.rol_nombre}</td>
                    <td>{u.tipo_usuario}</td>
                    <td title={u.prestador || ''} style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {u.prestador || '—'}</td>
                    <td className="text-nowrap">{fmtFecha(u.ultimo_acceso) || <span className="text-muted">Nunca</span>}</td>
                    <td>{u.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>}</td>
                    <td><button className="btn btn-xs btn-outline-primary" title="Editar" onClick={() => abrirUsuario(u)}>
                      <i className="fas fa-pen"></i></button></td>
                  </tr>
                ))}
                {!cargando && usuarios.length === 0 && (
                  <tr><td colSpan={9} className="text-center py-4 text-muted">
                    {hayFiltros ? 'Ningún usuario coincide con los filtros.' : 'Sin usuarios'}</td></tr>)}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="row g-2">
          {/* Lista de roles */}
          <div className="col-md-4">
            <div className="tbl-scroll">
              <table className="table table-hover s-tbl mb-0">
                <thead><tr><th>Rol</th><th className="text-center">Usuarios</th><th></th></tr></thead>
                <tbody>{roles.map(r => (
                  <tr key={r.id} onClick={() => abrirPermisos(r)} style={{ cursor: 'pointer' }}
                      className={rolSel?.id === r.id ? 'table-active' : ''}>
                    <td><strong style={{ fontWeight: 600 }}>{r.nombre}</strong>
                      {r.descripcion && <div className="text-muted" style={{ fontSize: '.65rem' }}>{r.descripcion}</div>}</td>
                    <td className="text-center" title={`${r.usuarios_activos} activo(s) de ${r.usuarios}`}>{r.usuarios}</td>
                    <td className="text-end text-nowrap">
                      <button className="btn btn-xs btn-outline-secondary" title="Editar nombre y descripción"
                              onClick={e => { e.stopPropagation(); abrirModalRol(r); }}><i className="fas fa-pen"></i></button>
                    </td>
                  </tr>))}
                </tbody>
              </table>
            </div>
            <small className="text-muted d-block mt-1" style={{ fontSize: '.66rem' }}>
              Haz clic en un rol para ver y editar sus permisos.</small>
          </div>

          {/* Permisos del rol seleccionado */}
          <div className="col-md-8">
            {rolSel ? (
              <div className="card p-2">
                <div className="d-flex align-items-center mb-2">
                  <strong>Permisos · {rolSel.nombre}</strong>
                  {hayCambios && <span className="badge bg-warning text-dark ms-2" style={{ fontSize: '.62rem' }}>Cambios sin guardar</span>}
                </div>
                {esAdminSel && (
                  <div className="alert alert-info py-2 mb-2" style={{ fontSize: '.75rem' }}>
                    <i className="fas fa-circle-info me-1"></i>
                    El rol <strong>Administrador</strong> tiene acceso total a todos los módulos; sus permisos no se pueden restringir.
                  </div>
                )}
                <table className="table s-tbl mb-2">
                  <thead><tr>
                    <th>Módulo</th>
                    {ACCIONES.map(([c, t]) => (
                      <th key={c} className="text-center">
                        {esAdminSel ? t : (
                          <button className="btn btn-link p-0 text-decoration-none" style={{ fontSize: 'inherit', color: 'inherit', textTransform: 'inherit' }}
                                  title={`Marcar / desmarcar "${t}" en todos los módulos`} onClick={() => toggleColumna(c)}>{t}</button>)}
                      </th>))}
                    <th className="text-center">Todo</th>
                  </tr></thead>
                  <tbody>{permisos.map((p, i) => (
                    <Fragment key={p.id_modulo}>
                      {/* Encabezado de grupo (igual que los menús de la barra superior) */}
                      {(i === 0 || permisos[i - 1].grupo !== p.grupo) && (
                        <tr><td colSpan={6} className="fw-bold text-secondary"
                                style={{ background: '#f4f5f7', fontSize: '.66rem', textTransform: 'uppercase', letterSpacing: '.3px' }}>
                          {p.grupo}</td></tr>)}
                      <tr>
                        <td className="ps-3">{p.nombre}
                          {p.codigo === 'evaluacion' && <span className="badge bg-light text-dark border ms-1" style={{ fontSize: '.58rem' }}>en desarrollo</span>}</td>
                        {ACCIONES.map(([c]) => (
                          <td key={c} className="text-center">
                            {aplica(p, c)
                              ? <input type="checkbox" className="form-check-input" disabled={esAdminSel}
                                       checked={esAdminSel || !!p[c]} onChange={() => togglePerm(i, c)} />
                              : <span className="text-muted" title="No aplica a este módulo">—</span>}
                          </td>))}
                        <td className="text-center">
                          <input type="checkbox" className="form-check-input" disabled={esAdminSel} title="Todos los permisos de este módulo"
                                 checked={esAdminSel || filaCompleta(p)} onChange={() => toggleFila(i)} /></td>
                      </tr>
                    </Fragment>))}
                  </tbody>
                </table>
                {!esAdminSel && (
                  <div className="d-flex align-items-center gap-2">
                    <small className="text-muted" style={{ fontSize: '.66rem' }}>
                      "Ver" muestra el módulo en el menú. Crear, editar o eliminar activan "Ver" automáticamente. "—" = no aplica.</small>
                    <button className="btn btn-sm btn-outline-secondary ms-auto" disabled={!hayCambios}
                            onClick={() => setPermisos(JSON.parse(permisosOrig))}>Descartar</button>
                    <button className="btn btn-sm btn-success" disabled={!hayCambios} onClick={salvarPermisos}>
                      <i className="fas fa-floppy-disk me-1"></i>Guardar permisos</button>
                  </div>
                )}
              </div>
            ) : <div className="text-muted p-3">Selecciona un rol para editar sus permisos.</div>}
          </div>
        </div>
      )}

      {/* Modal usuario */}
      {modal && (
        <div className="modal-backdrop-sontec">
          <div className="modal-sontec lg">
            <div className="modal-sontec-head">
              <strong><i className="fas fa-user-gear me-2 text-secondary"></i>{modal.id ? 'Editar' : 'Nuevo'} Usuario</strong>
              <button className="btn-close" onClick={cerrarUsuario}></button></div>
            <div className="modal-sontec-body">
              {msg && <div className="alert alert-danger py-2" style={{ fontSize: '.8rem' }}>
                <i className="fas fa-exclamation-triangle me-1"></i>{msg}</div>}
              <div className="sec-label">Datos personales</div>
              <div className="row g-2">
                <div className="col-md-4"><label className="form-label-xs">Nombre *</label>
                  <input className="form-control form-control-sm" value={modal.nombre} onChange={e => set('nombre', e.target.value)} autoFocus /></div>
                <div className="col-md-4"><label className="form-label-xs">Apellido</label>
                  <input className="form-control form-control-sm" value={modal.apellido} onChange={e => set('apellido', e.target.value)} /></div>
                <div className="col-md-4"><label className="form-label-xs">Cargo</label>
                  <input className="form-control form-control-sm" value={modal.cargo} onChange={e => set('cargo', e.target.value)} /></div>
                <div className="col-md-8"><label className="form-label-xs">Email *</label>
                  <input type="email" className="form-control form-control-sm" value={modal.email} onChange={e => set('email', e.target.value)} /></div>
                <div className="col-md-4"><label className="form-label-xs">Teléfono</label>
                  <input className="form-control form-control-sm" value={modal.telefono} onChange={e => set('telefono', e.target.value)} /></div>

                <div className="col-12"><div className="sec-label mt-1">Rol y vínculo</div></div>
                <div className="col-md-4"><label className="form-label-xs">Rol *</label>
                  <select className="form-select form-select-sm" value={modal.id_rol} disabled={esYo}
                          onChange={e => set('id_rol', e.target.value ? Number(e.target.value) : '')}>
                    <option value="">— Seleccionar rol —</option>
                    {roles.map(r => <option key={r.id} value={r.id}>{r.nombre}</option>)}</select></div>
                <div className="col-md-2"><label className="form-label-xs">Tipo *</label>
                  <select className="form-select form-select-sm" value={modal.tipo_usuario} onChange={e => set('tipo_usuario', e.target.value)}>
                    <option>EPS</option><option>IPS</option></select></div>
                {modal.tipo_usuario === 'IPS' ? (
                  <div className="col-md-6"><label className="form-label-xs">Prestador (IPS) *</label>
                    <select className="form-select form-select-sm" value={modal.id_prestador || ''} onChange={e => set('id_prestador', e.target.value)}>
                      <option value="">— Seleccionar —</option>
                      {prestadores.map(p => <option key={p.id} value={p.id}>{p.razon_social}</option>)}</select></div>
                ) : <div className="col-md-6 d-flex align-items-end"><small className="text-muted" style={{ fontSize: '.66rem' }}>
                      Los usuarios EPS no se vinculan a un prestador.</small></div>}
                {/* Qué podrá hacer el usuario con el rol elegido */}
                {accesoRol && (
                  <div className="col-12">
                    <div className="border rounded px-2 py-1" style={{ fontSize: '.7rem', background: '#f8f9fa' }}>
                      <i className="fas fa-key me-1 text-secondary"></i><strong>Acceso del rol:</strong>{' '}
                      {accesoRol === 'todo' ? 'Acceso total a todos los módulos.'
                        : accesoRol.length === 0 ? <span className="text-danger">Ningún módulo (el usuario no podrá ver nada).</span>
                        : accesoRol.map((m, i) => <span key={m.nombre}>{i > 0 && ' · '}{m.nombre} <span className="text-muted">({m.acciones})</span></span>)}
                    </div>
                  </div>)}

                <div className="col-12"><div className="sec-label mt-1">Datos de acceso</div></div>
                <div className="col-md-4"><label className="form-label-xs">Usuario *</label>
                  <input className="form-control form-control-sm" value={modal.nombre_usuario} disabled={!!modal.id}
                         onChange={e => set('nombre_usuario', e.target.value)} />
                  {!modal.id && <small className="text-muted" style={{ fontSize: '.64rem' }}>Mín. 4: letras, números, punto o guion bajo. No se puede cambiar después.</small>}</div>
                <div className="col-md-5"><label className="form-label-xs">{modal.id ? 'Nueva contraseña (opcional)' : 'Contraseña *'}</label>
                  <div className="input-group input-group-sm">
                    <input type={verPwd ? 'text' : 'password'} className="form-control" value={modal.password}
                           placeholder={modal.id ? 'Dejar vacío para no cambiar' : ''} autoComplete="new-password"
                           onChange={e => set('password', e.target.value)} />
                    <button type="button" className="btn btn-outline-secondary" title={verPwd ? 'Ocultar' : 'Mostrar'}
                            onClick={() => setVerPwd(v => !v)}><i className={`fas ${verPwd ? 'fa-eye-slash' : 'fa-eye'}`}></i></button>
                  </div>
                  {(!modal.id || modal.password) && (
                    <div className="d-flex gap-2 mt-1" style={{ fontSize: '.64rem' }}>
                      {reglasPwd(modal.password).map(([t, okR]) => (
                        <span key={t} className={okR ? 'text-success' : 'text-muted'}>
                          <i className={`fas ${okR ? 'fa-check' : 'fa-circle'} me-1`} style={okR ? undefined : { fontSize: '.4rem', verticalAlign: 'middle' }}></i>{t}</span>))}
                    </div>)}
                </div>
                <div className="col-md-3"><label className="form-label-xs">Estado</label>
                  <select className="form-select form-select-sm" value={modal.activo ? '1' : '0'} disabled={esYo}
                          onChange={e => set('activo', e.target.value === '1')}>
                    <option value="1">Activo</option><option value="0">Inactivo</option></select></div>
                {esYo && <div className="col-12"><small className="text-muted" style={{ fontSize: '.66rem' }}>
                  <i className="fas fa-lock me-1"></i>Es tu propio usuario: no puedes cambiar tu rol ni desactivarte.</small></div>}
              </div>
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={cerrarUsuario}>Cancelar</button>
              <button className="btn btn-sm btn-success" onClick={guardar} disabled={guardando}>
                <i className={`fas ${guardando ? 'fa-spinner fa-spin' : 'fa-floppy-disk'} me-1`}></i>Guardar</button>
            </div>
          </div>
        </div>
      )}

      {/* Modal rol */}
      {modalRol && (
        <div className="modal-backdrop-sontec">
          <div className="modal-sontec" style={{ maxWidth: 460 }}>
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
              {!modalRol.id && <small className="text-muted" style={{ fontSize: '.64rem' }}>
                Tras crearlo, asigna sus permisos por módulo en esta misma pestaña.</small>}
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
