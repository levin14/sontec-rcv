import { useState, useEffect, useCallback } from 'react';
import {
  listarServicios, crearServicio, editarServicio, resumenMismoCups,
  listarMedicamentos, crearMedicamento, editarMedicamento, eliminarCatalogo,
} from '../../api/catalogos';
import { useAuth } from '../../context/AuthContext';
import TotalFilas from '../../components/TotalFilas';
import CampoLectura from '../../components/CampoLectura';
// Cálculo ÚNICO de servicios (fórmulas de la plantilla NT_RCV)
import {
  calcularServicio, frecuenciasReferencia, PERIODICIDADES, PCT_CUMPLIMIENTO_ANUAL,
  ETIQUETA_PERIODICIDAD, esUnicaVez, normalizarPeriodicidad,
} from '../../utils/calculoServicio';

const fmtCOP = (n) => '$' + Math.round(Number(n) || 0).toLocaleString('es-CO');
// Frecuencias: sin ceros de relleno ("4" en vez de "4.0000"), hasta 6 decimales
const fmtFrec = (n) => Number(n || 0).toLocaleString('es-CO', { maximumFractionDigits: 6 });
const POR_PAGINA = 25;
// El catálogo guarda «MIXTO» (la BD solo admite ese valor)
const PATOLOGIAS = ['DM', 'HTA', 'MIXTO'];
const ESTADIOS = ['1y2', '2', '3A', '3B', '4', '5', 'SIN ESTADIO'];
// Color por patología (mismo criterio en todo SONTEC: identidad, no estado)
const COLOR_PAT = { DM: 'bg-info text-dark', HTA: 'bg-danger', MIXTO: 'bg-primary', MIXTOS: 'bg-primary' };

const svcVacio = {
  patologia: 'DM', estadio: '1y2', codigo_cups: '', descripcion: '', servicios_habilitados: 1,
  agrupador: '', desc_agrupador: '', frec_gpc: 'ANUAL', frec_anual: 1, frec_mensual: 0.083333,
  tarifa_referencia: 0, activo: true,
};
// Agrupadores de servicios (columna F de la plantilla) con su código de capítulo CUPS: al elegir
// la descripción se guarda también el código, para que nunca queden desalineados.
const AGRUPADORES = [
  { codigo: '89', nombre: 'CONSULTA, MEDICIONES ANATÓMICAS, FISIOLÓGICAS, EXÁMENES MANUALES Y ANATOMOPATOLÓGICOS' },
  { codigo: '88', nombre: 'IMAGENOLOGÍA CON OTRAS TÉCNICAS NO RADIOLÓGICAS' },
  { codigo: '90', nombre: 'LABORATORIO CLÍNICO' },
];
// Campos del formulario que se pueden igualar en todos los registros del mismo CUPS
// (columna = la que se compara en el resumen del backend; ver = cómo se muestra el valor nuevo)
const CAMPOS_CUPS = {
  descripcion:           { etiqueta: 'Descripción',           columna: 'descripcion',           ver: v => v },
  desc_agrupador:        { etiqueta: 'Agrupador',             columna: 'desc_agrupador',        ver: v => v },
  frec_gpc:              { etiqueta: 'Frec. según GPC',       columna: 'frec_gpc',              ver: v => ETIQUETA_PERIODICIDAD[v] || v },
  tarifa_referencia:     { etiqueta: 'Tarifa de referencia',  columna: 'tarifa_referencia',     ver: v => fmtCOP(v) },
  servicios_habilitados: { etiqueta: 'Servicios habilitados', columna: 'servicios_habilitados', ver: v => v },
};
// Simulación del cálculo en el formulario (no se guarda): período de la NT, población y % de
// cumplimiento anual. En cada NT se usan su período y su población reales.
const SIM_INICIAL = { periodo: 12, poblacion: 0, pct: PCT_CUMPLIMIENTO_ANUAL };
const medVacio = {
  codigo_cum: '', nombre: '', forma_farmaceutica: '', principio_activo: '', concentracion: '',
  via_administracion: '', frec_diaria: 1, frec_mensual: 30, costo_unitario_referencia: 0, activo: true,
};
const FILTROS_VACIOS = { q: '', activo: '', pat: '', est: '', cups: '' };


/**
 * Módulo "Modificar Tecnologías": catálogos de Servicios y Tecnologías y de Medicamentos.
 * Lista con filtros (búsqueda con espera, patología, estadio, CUPS, estado), paginación,
 * columnas Descripción y Agrupador en varias líneas (scroll horizontal) y acciones según los
 * permisos del rol. Un ítem usado en alguna NT se inactiva en lugar de eliminarse.
 */
export default function Catalogos() {
  const { puede } = useAuth();
  const PERM = {
    crear: puede('modificar_tecnologias', 'crear'),
    editar: puede('modificar_tecnologias', 'editar'),
    eliminar: puede('modificar_tecnologias', 'eliminar'),
  };
  const [tab, setTab] = useState('svc');
  const [f, setF] = useState(FILTROS_VACIOS);
  const [deb, setDeb] = useState({ q: '', cups: '' });      // textos con espera (no consulta en cada tecla)
  const [data, setData] = useState({ data: [], total: 0, pagina: 1, paginas: 1 });
  const [pagina, setPagina] = useState(1);
  const [cargando, setCargando] = useState(false);
  const [aviso, setAviso] = useState(null);                  // { tipo, texto }
  const [modal, setModal] = useState(null);                  // ítem en edición (o nuevo)
  const [modalOrig, setModalOrig] = useState('');
  const [msg, setMsg] = useState('');
  const [exitoModal, setExitoModal] = useState('');          // confirmación de guardado DENTRO del formulario (servicios)
  const [guardando, setGuardando] = useState(false);
  const [confirmar, setConfirmar] = useState(null);          // ítem a eliminar / inactivar
  const [confirmarCups, setConfirmarCups] = useState(null);  // { total, campos, valores } antes de guardar en el mismo CUPS
  const [sim, setSim] = useState(SIM_INICIAL);               // simulación del cálculo (servicios)

  const svc = tab === 'svc';
  const setFiltro = (k, v) => { setF(x => ({ ...x, [k]: v })); setPagina(1); };

  useEffect(() => {
    const t = setTimeout(() => setDeb({ q: f.q.trim(), cups: f.cups.trim() }), 300);
    return () => clearTimeout(t);
  }, [f.q, f.cups]);

  const cargar = useCallback(() => {
    const params = { pagina, por_pagina: POR_PAGINA };
    if (deb.q) params.q = deb.q;
    if (f.activo) params.activo = f.activo;
    if (svc) {
      if (f.pat) params.patologia = f.pat;
      if (f.est) params.estadio = f.est;
      if (deb.cups) params.cups = deb.cups;
    }
    setCargando(true);
    (svc ? listarServicios : listarMedicamentos)(params)
      .then(r => r.success && setData(r.data))
      .catch(e => setAviso({ tipo: 'danger', texto: e.response?.data?.message || e.message }))
      .finally(() => setCargando(false));
  }, [svc, deb, f.activo, f.pat, f.est, pagina]);
  useEffect(() => { cargar(); }, [cargar]);

  function cambiarTab(t) { setTab(t); setPagina(1); setF(FILTROS_VACIOS); setData({ data: [], total: 0, pagina: 1, paginas: 1 }); }
  const hayFiltros = f.q || f.activo || (svc && (f.pat || f.est || f.cups));
  function limpiar() { setF(FILTROS_VACIOS); setPagina(1); }
  function avisar(texto, tipo = 'success') { setAviso({ texto, tipo }); }

  // ─────────── Modal crear / editar ───────────
  function abrir(row) {
    const inicial = row ? { ...row } : (svc ? { ...svcVacio } : { ...medVacio });
    setMsg(''); setExitoModal(''); setModal(inicial); setModalOrig(JSON.stringify(inicial)); setSim(SIM_INICIAL);
  }
  // No se cierra al hacer clic afuera; si hay cambios, pide confirmación
  function cerrarModal() {
    if (JSON.stringify(modal) !== modalOrig && !window.confirm('Hay cambios sin guardar. ¿Cerrar y descartarlos?')) return;
    setModal(null);
  }
  const set = (k, v) => setModal(m => {
    const n = { ...m, [k]: v };
    // Servicios: las frecuencias de referencia (12 meses) se derivan de la periodicidad GPC con la
    // función única (no se escriben a mano). Medicamentos: mensual sugerida = diaria × 30 (editable)
    if (svc && k === 'frec_gpc') [n.frec_anual, n.frec_mensual] = frecuenciasReferencia(v);
    // Agrupador: la descripción elegida define también su código (88 / 89 / 90)
    if (svc && k === 'desc_agrupador') n.agrupador = AGRUPADORES.find(a => a.nombre === v)?.codigo || '';
    if (!svc && k === 'frec_diaria') n.frec_mensual = (Number(v) || 0) * 30;
    return n;
  });

  function validar(m) {
    const faltan = svc
      ? [['codigo_cups', 'CUPS'], ['descripcion', 'Descripción'], ['desc_agrupador', 'Agrupador'], ['frec_gpc', 'Frec. GPC']]
          .filter(([k]) => !String(m[k] || '').trim())
      : [['codigo_cum', 'CUM/IUM'], ['nombre', 'Nombre']].filter(([k]) => !String(m[k] || '').trim());
    if (faltan.length) return `Complete: ${faltan.map(([, t]) => t).join(', ')}.`;
    const nums = svc ? [['servicios_habilitados', 'Servicios habilitados'], ['tarifa_referencia', 'Tarifa']]
                     : [['frec_diaria', 'Frec. diaria'], ['frec_mensual', 'Frec. mensual'], ['costo_unitario_referencia', 'Costo unitario']];
    const malos = nums.filter(([k]) => !(Number(m[k]) >= 0) || m[k] === '');
    return malos.length ? `Valor no válido en: ${malos.map(([, t]) => t).join(', ')}.` : '';
  }

  // Campos que se copian a todos los registros con el mismo CUPS, SOLO si el usuario los cambió
  // (así cambiar la tarifa no borra la frecuencia propia de cada estadio ni las descripciones
  // «(Inicial)/(Segunda)/(Tercera)»). Patología, estadio y estado nunca se copian.
  function camposCambiados(m) {
    const o = JSON.parse(modalOrig || '{}');
    const txt = (v) => String(v ?? '').trim();
    return Object.keys(CAMPOS_CUPS).filter(k =>
      k === 'frec_gpc' ? normalizarPeriodicidad(m[k]) !== normalizarPeriodicidad(o[k])
      : k === 'tarifa_referencia' || k === 'servicios_habilitados' ? Number(m[k]) !== Number(o[k])
      : txt(m[k]) !== txt(o[k]));
  }

  async function guardar() {
    const err = validar(modal);
    if (err) { setMsg(err); return; }
    // Editar servicio con campos cambiados: antes de guardar, confirmar cuántos registros del
    // mismo CUPS se van a actualizar (si es el único registro con ese CUPS, se guarda directo)
    if (svc && modal.id) {
      const campos = camposCambiados(modal);
      if (campos.length) {
        try {
          const r = await resumenMismoCups(modal.id);
          if (!r.success) { setMsg(r.message); return; }
          if (r.data.total > 1) { setConfirmarCups({ ...r.data, campos }); return; }
        } catch (e) { setMsg(e.response?.data?.message || e.message); return; }
      }
      return guardarServicio(campos);
    }
    return guardarServicio([]);
  }

  async function guardarServicio(camposCups) {
    setConfirmarCups(null);
    setMsg(''); setExitoModal(''); setGuardando(true);
    try {
      let r;
      if (svc) r = modal.id ? await editarServicio(modal.id, { ...modal, campos_cups: camposCups })
                            : await crearServicio(modal);
      else     r = modal.id ? await editarMedicamento(modal.id, modal) : await crearMedicamento(modal);
      if (r.success) {
        const et = svc ? modal.codigo_cups : modal.codigo_cum;
        const n = r.data?.actualizados || 1;
        const texto = `${svc ? 'Servicio' : 'Medicamento'} ${et} ${modal.id ? 'actualizado' : 'creado'}${n > 1 ? ` en ${n} registros` : ''}.`;
        if (svc) {
          // Servicios: la confirmación se muestra DENTRO del formulario y el modal sigue abierto.
          // Si era nuevo, el formulario pasa a editar el registro recién creado (con su id), así
          // un segundo «Guardar» actualiza en lugar de crear un duplicado.
          const guardado = modal.id ? modal : { ...modal, id: r.data?.id };
          setModal(guardado); setModalOrig(JSON.stringify(guardado));   // sin cambios pendientes al cerrar
          setExitoModal(texto);
        } else {
          avisar(texto); setModal(null);
        }
        cargar();                                                    // refresca la tabla de fondo
      } else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setGuardando(false); }
  }

  // ─────────── Eliminar / inactivar (con diálogo propio) ───────────
  async function confirmarEliminar() {
    const row = confirmar;
    try {
      const r = await eliminarCatalogo(tab, row.id);
      if (r.success) { avisar(r.message); cargar(); } else avisar(r.message, 'danger');
    } catch (e) { avisar(e.response?.data?.message || e.message, 'danger'); }
    finally { setConfirmar(null); }
  }

  const desde = data.total ? (data.pagina - 1) * POR_PAGINA + 1 : 0;
  const hasta = Math.min(data.pagina * POR_PAGINA, data.total);
  // Sin columna «En uso»: el dato en_uso se sigue usando para la eliminación protegida
  // (botón Inactivar en vez de Eliminar y su diálogo) y el aviso del formulario
  const columnas = 11;
  const estado = (r) => (r.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>);
  const acciones = (r) => (
    <td className="text-nowrap">
      {PERM.editar && <button className="btn btn-xs btn-outline-primary me-1" title="Editar" onClick={() => abrir(r)}>
        <i className="fas fa-pen"></i></button>}
      {PERM.eliminar && <button className="btn btn-xs btn-outline-danger" title={r.en_uso > 0 ? 'Inactivar (está en uso)' : 'Eliminar'}
                                onClick={() => setConfirmar(r)}><i className={`fas ${r.en_uso > 0 ? 'fa-ban' : 'fa-trash'}`}></i></button>}
      {!PERM.editar && !PERM.eliminar && <span className="text-muted">—</span>}
    </td>);

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio entre filtros y paginación
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-screwdriver-wrench me-2 text-secondary"></i>Modificar Tecnologías</h5>
        {PERM.crear && (
          <button className="btn btn-sm btn-success ms-auto" onClick={() => abrir(null)}>
            <i className="fas fa-plus me-1"></i>{svc ? 'Nuevo servicio' : 'Nuevo medicamento'}
          </button>)}
      </div>

      {aviso && (
        <div className={`alert alert-${aviso.tipo} py-2 d-flex align-items-center`}>
          <i className={`fas ${aviso.tipo === 'success' ? 'fa-circle-check' : 'fa-triangle-exclamation'} me-2`}></i>{aviso.texto}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso(null)} aria-label="Cerrar"></button>
        </div>)}

      {/* Pestañas */}
      <ul className="nav nav-tabs mb-2">
        <li className="nav-item"><button className={`nav-link${svc ? ' active' : ''}`} onClick={() => cambiarTab('svc')}>
          <i className="fas fa-stethoscope me-1"></i>Servicios y Tecnologías</button></li>
        <li className="nav-item"><button className={`nav-link${!svc ? ' active' : ''}`} onClick={() => cambiarTab('med')}>
          <i className="fas fa-pills me-1"></i>Medicamentos</button></li>
      </ul>

      {/* Filtros en una fila */}
      <div className="d-flex gap-2 mb-2 flex-wrap align-items-center">
        <input className="form-control form-control-sm" style={{ width: 260 }}
               placeholder={svc ? '🔍 Descripción, agrupador o CUPS…' : '🔍 CUM, nombre o principio activo…'}
               value={f.q} onChange={e => setFiltro('q', e.target.value)} />
        {svc && (<>
          <select className="form-select form-select-sm" style={{ width: 130 }} title="Patología" value={f.pat}
                  onChange={e => setFiltro('pat', e.target.value)}>
            <option value="">Pat.: todas</option>
            {PATOLOGIAS.map(x => <option key={x} value={x}>{x}</option>)}
          </select>
          <select className="form-select form-select-sm" style={{ width: 150 }} title="Estadio" value={f.est}
                  onChange={e => setFiltro('est', e.target.value)}>
            <option value="">Estadio: todos</option>
            {ESTADIOS.map(x => <option key={x} value={x}>{x}</option>)}
          </select>
          <input className="form-control form-control-sm" style={{ width: 130 }} title="Código CUPS"
                 placeholder="CUPS" value={f.cups} onChange={e => setFiltro('cups', e.target.value)} />
        </>)}
        <select className="form-select form-select-sm" style={{ width: 175 }} value={f.activo} onChange={e => setFiltro('activo', e.target.value)}>
          <option value="">Activos e inactivos</option>
          <option value="1">Solo activos</option>
          <option value="0">Solo inactivos</option>
        </select>
        {hayFiltros && (
          <button className="btn btn-sm btn-outline-secondary" onClick={limpiar}>
            <i className="fas fa-eraser me-1"></i>Limpiar</button>)}
        {/* Total de registros con los filtros aplicados (todas las páginas) y rango visible en esta página */}
        <TotalFilas total={data.total} cargando={cargando}
          detalle={data.total ? `mostrando ${desde.toLocaleString('es-CO')}–${hasta.toLocaleString('es-CO')}` : null} />
      </div>

      {/* Alto FIJO (tabla-scroll) en lugar de un tope de 560 px: el área no cambia con el número de
          filas; scroll vertical interno, encabezado fijo y columna de acciones fija. Mismo alto que todas las tablas. */}
      <div className="tbl-scroll tabla-scroll">
        {svc ? (
          // Más ancha que la pantalla a propósito: Descripción y Agrupador se leen completos (texto
          // en varias líneas) y el resto se recorre con el scroll horizontal del contenedor
          <table className="table table-hover s-tbl tabla-acciones-fija" style={{ minWidth: 1500 }}>
            <thead><tr>
              <th>ID</th><th>Pat.</th><th>Estadio</th><th>CUPS</th><th>Descripción</th><th>Agrupador</th>
              <th className="text-end">F. anual</th><th className="text-end">F. mensual</th><th className="text-end">Tarifa</th>
              <th>Estado</th><th>Acciones</th>
            </tr></thead>
            <tbody>
              {!cargando && data.data.length === 0 && <FilaVacia cols={columnas} hayFiltros={hayFiltros} limpiar={limpiar} />}
              {data.data.map(r => (
                <tr key={r.id} className={r.activo ? '' : 'text-muted'}>
                  <td className="text-muted">{r.id}</td>
                  <td><span className={`badge ${COLOR_PAT[r.patologia] || 'bg-secondary'}`}>{r.patologia}</span></td>
                  <td className="text-nowrap">{r.estadio}</td>
                  <td><code>{r.codigo_cups}</code></td>
                  <td className="celda-multilinea" style={{ minWidth: 340 }}>{r.descripcion}</td>
                  <td className="celda-multilinea" style={{ minWidth: 260 }}>{r.desc_agrupador || '—'}</td>
                  <td className="text-end tabular">{fmtFrec(r.frec_anual)}</td>
                  <td className="text-end tabular">{fmtFrec(r.frec_mensual)}</td>
                  <td className="text-end tabular">{fmtCOP(r.tarifa_referencia)}</td>
                  <td>{estado(r)}</td>
                  {acciones(r)}
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <table className="table table-hover s-tbl tabla-acciones-fija" style={{ minWidth: 1150 }}>
            <thead><tr>
              <th>ID</th><th>CUM</th><th>Nombre</th><th>Principio activo</th><th>Concentr.</th><th>Vía</th>
              <th className="text-end">F. diaria</th><th className="text-end">F. mensual</th><th className="text-end">Costo U.</th>
              <th>Estado</th><th>Acciones</th>
            </tr></thead>
            <tbody>
              {!cargando && data.data.length === 0 && <FilaVacia cols={columnas} hayFiltros={hayFiltros} limpiar={limpiar}
                texto={hayFiltros ? null : 'El catálogo de medicamentos está vacío.'} />}
              {data.data.map(r => (
                <tr key={r.id} className={r.activo ? '' : 'text-muted'}>
                  <td className="text-muted">{r.id}</td>
                  <td><code>{r.codigo_cum}</code></td>
                  <td title={r.nombre} style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.nombre}</td>
                  <td>{r.principio_activo || '—'}</td>
                  <td>{r.concentracion || '—'}</td>
                  <td>{r.via_administracion || '—'}</td>
                  <td className="text-end tabular">{fmtFrec(r.frec_diaria)}</td>
                  <td className="text-end tabular">{fmtFrec(r.frec_mensual)}</td>
                  <td className="text-end tabular">{fmtCOP(r.costo_unitario_referencia)}</td>
                  <td>{estado(r)}</td>
                  {acciones(r)}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Paginación */}
      {data.paginas > 1 && (
        <div className="d-flex gap-1 mt-2 justify-content-end align-items-center">
          <button className="btn btn-xs btn-outline-secondary" disabled={pagina <= 1} onClick={() => setPagina(1)} title="Primera">«</button>
          <button className="btn btn-xs btn-outline-secondary" disabled={pagina <= 1} onClick={() => setPagina(p => p - 1)} title="Anterior">‹</button>
          <span className="small px-2">Pág. {data.pagina} / {data.paginas}</span>
          <button className="btn btn-xs btn-outline-secondary" disabled={pagina >= data.paginas} onClick={() => setPagina(p => p + 1)} title="Siguiente">›</button>
          <button className="btn btn-xs btn-outline-secondary" disabled={pagina >= data.paginas} onClick={() => setPagina(data.paginas)} title="Última">»</button>
        </div>)}

      {/* ─────────── Modal crear / editar ─────────── */}
      {modal && (
        <div className="modal-backdrop-sontec">
          <div className="modal-sontec" style={{ maxWidth: 780 }} role="dialog" aria-modal="true">
            <div className="modal-sontec-head">
              <div style={{ minWidth: 0 }}>
                <strong><i className={`fas ${svc ? 'fa-stethoscope' : 'fa-pills'} me-2`}></i>
                  {modal.id ? 'Editar' : 'Nuevo'} {svc ? 'servicio' : 'medicamento'}</strong>
                {modal.id && <div className="text-muted mt-1" style={{ fontSize: '.8rem' }}>
                  <code>{svc ? modal.codigo_cups : modal.codigo_cum}</code> · ID {modal.id}</div>}
              </div>
              <button className="btn-close" onClick={cerrarModal} aria-label="Cerrar"></button>
            </div>
            <div className="modal-sontec-body">
              {/* Confirmación de guardado arriba de los campos: visible sin cerrar el formulario */}
              {exitoModal && (
                <div className="alert alert-success py-2 d-flex align-items-center" role="status">
                  <i className="fas fa-circle-check me-2"></i>{exitoModal}
                  <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setExitoModal('')} aria-label="Cerrar"></button>
                </div>)}
              {msg && <div className="alert alert-danger py-2"><i className="fas fa-triangle-exclamation me-2"></i>{msg}</div>}
              {modal.en_uso > 0 && (
                <div className="alert alert-info py-2" style={{ fontSize: '.78rem' }}>
                  <i className="fas fa-circle-info me-2"></i>
                  Se usa en <strong>{modal.en_uso} nota(s) técnica(s)</strong>. Los cambios aplican a las NT nuevas;
                  las NT ya creadas conservan su tarifa y frecuencias.
                </div>)}
              {svc ? (
                <>
                  <div className="sec-label mt-0">Identificación</div>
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
                    <div className="col-12"><label className="form-label-xs" htmlFor="svc-agrupador">Agrupador (F) *</label>
                      {/* Lista cerrada: los 3 agrupadores de la plantilla (se guarda también su código) */}
                      <select id="svc-agrupador" className="form-select form-select-sm" value={modal.desc_agrupador || ''}
                              onChange={e => set('desc_agrupador', e.target.value)}>
                        <option value="">— Seleccionar —</option>
                        {/* Conserva un valor antiguo que no esté en la lista (al editar), para no perderlo en silencio */}
                        {modal.desc_agrupador && !AGRUPADORES.some(a => a.nombre === modal.desc_agrupador) &&
                          <option value={modal.desc_agrupador}>{modal.desc_agrupador}</option>}
                        {AGRUPADORES.map(a => <option key={a.codigo} value={a.nombre}>{a.nombre}</option>)}
                      </select></div>
                  </div>

                  {/* ── Datos del servicio que se GUARDAN (entradas) ── */}
                  <div className="sec-label">Frecuencia y tarifa</div>
                  <div className="row g-2">
                    <div className="col-md-4"><label className="form-label-xs" htmlFor="svc-gpc">Frec. según GPC (G) *</label>
                      {/* Periodicidad: define la frecuencia anual (PERIODO ÷ meses del ciclo) */}
                      <select id="svc-gpc" className="form-select form-select-sm" value={modal.frec_gpc || ''}
                              onChange={e => set('frec_gpc', e.target.value)}>
                        {!PERIODICIDADES.includes(modal.frec_gpc) && !esUnicaVez(modal.frec_gpc) &&
                          <option value="">— Seleccionar —</option>}
                        {PERIODICIDADES.map(p => <option key={p} value={p}>{ETIQUETA_PERIODICIDAD[p] || p}</option>)}
                        {/* Control de seguimiento del catálogo («A LOS 3 MESES DE LA PRIMERA»…): se conserva
                            su texto y se calcula como ÚNICA VEZ */}
                        {esUnicaVez(modal.frec_gpc) && !PERIODICIDADES.includes(modal.frec_gpc) &&
                          <option value={modal.frec_gpc}>{modal.frec_gpc} (única vez)</option>}
                      </select></div>
                    <div className="col-md-4"><label className="form-label-xs" htmlFor="svc-hab">Servicios habilitados (C) *</label>
                      <input id="svc-hab" type="number" min={0} step={1} className="form-control form-control-sm"
                             value={modal.servicios_habilitados} onChange={e => set('servicios_habilitados', e.target.value)} /></div>
                    <div className="col-md-4"><label className="form-label-xs" htmlFor="svc-tarifa">Tarifa de referencia (M) *</label>
                      <input id="svc-tarifa" type="number" min={0} className="form-control form-control-sm" value={modal.tarifa_referencia}
                             onChange={e => set('tarifa_referencia', e.target.value)} />
                      <small className="text-muted" style={{ fontSize: '.66rem' }}>{fmtCOP(modal.tarifa_referencia)}</small></div>
                  </div>

                  {/* ── Cálculo con las fórmulas de la plantilla (función única calcularServicio) ──
                      Período, población y % son de SIMULACIÓN: en cada NT se usan los suyos.
                      Los valores calculados son de solo lectura y se actualizan al cambiar cualquier entrada. */}
                  <div className="sec-label">Cálculo según la plantilla</div>
                  {(() => {
                    const r = calcularServicio({
                      periodo: sim.periodo, periodicidad: modal.frec_gpc, poblacion: sim.poblacion,
                      tarifa: modal.tarifa_referencia, serviciosHabilitados: modal.servicios_habilitados, pctCumplimiento: sim.pct,
                    });
                    return (<>
                      <div className="row g-2 align-items-end">
                        <div className="col-md-4"><label className="form-label-xs" htmlFor="sim-periodo">Período de la NT (meses)</label>
                          <select id="sim-periodo" className="form-select form-select-sm" value={sim.periodo}
                                  onChange={e => setSim(s => ({ ...s, periodo: Number(e.target.value) }))}>
                            {Array.from({ length: 12 }, (_, i) => i + 1).map(m => <option key={m} value={m}>{m}</option>)}
                          </select></div>
                        <div className="col-md-4"><label className="form-label-xs" htmlFor="sim-pob">Población (J)</label>
                          <input id="sim-pob" type="number" min={0} step={1} className="form-control form-control-sm" value={sim.poblacion}
                                 onChange={e => setSim(s => ({ ...s, poblacion: e.target.value }))} /></div>
                        <div className="col-md-4"><label className="form-label-xs" htmlFor="sim-pct">% cumplimiento anual</label>
                          <input id="sim-pct" type="number" min={0} max={100} step="any" className="form-control form-control-sm" value={sim.pct}
                                 onChange={e => setSim(s => ({ ...s, pct: e.target.value }))} /></div>
                      </div>
                      <div className="row g-2 mt-1">
                        <div className="col-6 col-md-2"><CampoLectura etiqueta="Frec. anual (H)" valor={fmtFrec(r.frec_anual)}
                          title="PERIODO ÷ meses del ciclo (ANUAL = 1)" /></div>
                        <div className="col-6 col-md-2"><CampoLectura etiqueta="Frec. mensual (I)" valor={fmtFrec(r.frec_mensual)}
                          title="Frec. anual ÷ PERIODO" /></div>
                        <div className="col-6 col-md-2"><CampoLectura etiqueta="Cumpl. anual (K)" valor={fmtFrec(r.cumplimiento_anual)}
                          title="Población × Frec. anual × %" /></div>
                        <div className="col-6 col-md-2"><CampoLectura etiqueta="Cumpl. mensual (L)" valor={fmtFrec(r.cumplimiento_mensual)}
                          title="Población × Frec. mensual" /></div>
                        <div className="col-6 col-md-2"><CampoLectura etiqueta="Costo total (N)" valor={fmtCOP(r.costo_total)}
                          title="Tarifa × Cumpl. mensual × Servicios habilitados (mensual)" /></div>
                        <div className="col-6 col-md-2"><CampoLectura etiqueta={`Valor ${r.periodo} m`} valor={fmtCOP(r.valor_periodo)}
                          title="Costo total × PERIODO (valor del servicio en la NT)" /></div>
                      </div>
                    </>);
                  })()}
                </>
              ) : (
                <>
                  <div className="sec-label mt-0">Identificación</div>
                  <div className="row g-2">
                    <div className="col-md-4"><label className="form-label-xs">CUM/IUM *</label>
                      <input className="form-control form-control-sm" value={modal.codigo_cum} onChange={e => set('codigo_cum', e.target.value)} /></div>
                    <div className="col-md-5"><label className="form-label-xs">Nombre *</label>
                      <input className="form-control form-control-sm" value={modal.nombre} onChange={e => set('nombre', e.target.value)} /></div>
                    <div className="col-md-3"><label className="form-label-xs">Estado</label>
                      <select className="form-select form-select-sm" value={modal.activo ? '1' : '0'} onChange={e => set('activo', e.target.value === '1')}>
                        <option value="1">Activo</option><option value="0">Inactivo</option></select></div>
                    <div className="col-md-5"><label className="form-label-xs">Principio activo</label>
                      <input className="form-control form-control-sm" value={modal.principio_activo || ''} onChange={e => set('principio_activo', e.target.value)} /></div>
                    <div className="col-md-3"><label className="form-label-xs">Concentración</label>
                      <input className="form-control form-control-sm" value={modal.concentracion || ''} onChange={e => set('concentracion', e.target.value)} /></div>
                    <div className="col-md-4"><label className="form-label-xs">Vía de administración</label>
                      <input className="form-control form-control-sm" value={modal.via_administracion || ''} onChange={e => set('via_administracion', e.target.value)} /></div>
                  </div>
                  <div className="sec-label">Frecuencia y costo</div>
                  <div className="row g-2">
                    <div className="col-md-4"><label className="form-label-xs">Frec. diaria *</label>
                      <input type="number" min={0} className="form-control form-control-sm" value={modal.frec_diaria}
                             onChange={e => set('frec_diaria', e.target.value)} /></div>
                    <div className="col-md-4"><label className="form-label-xs">Frec. mensual *</label>
                      <input type="number" min={0} className="form-control form-control-sm" value={modal.frec_mensual}
                             onChange={e => set('frec_mensual', e.target.value)} />
                      <small className="text-muted" style={{ fontSize: '.66rem' }}>Se sugiere: frec. diaria × 30</small></div>
                    <div className="col-md-4"><label className="form-label-xs">Costo unitario *</label>
                      <input type="number" min={0} className="form-control form-control-sm" value={modal.costo_unitario_referencia}
                             onChange={e => set('costo_unitario_referencia', e.target.value)} />
                      <small className="text-muted" style={{ fontSize: '.66rem' }}>{fmtCOP(modal.costo_unitario_referencia)}</small></div>
                  </div>
                </>
              )}
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={cerrarModal}>Cancelar</button>
              <button className="btn btn-sm btn-success" onClick={guardar} disabled={guardando}>
                <i className={`fas ${guardando ? 'fa-spinner fa-spin' : 'fa-floppy-disk'} me-1`}></i>Guardar</button>
            </div>
          </div>
        </div>
      )}

      {/* ─────────── Confirmación: guardar en todos los registros del mismo CUPS ─────────── */}
      {confirmarCups && (
        <div className="modal-backdrop-sontec">
          <div className="modal-sontec" style={{ maxWidth: 520 }} role="alertdialog" aria-modal="true">
            <div className="modal-sontec-head">
              <strong><i className="fas fa-layer-group me-2"></i>Actualizar el CUPS {confirmarCups.codigo_cups}</strong>
              <button className="btn-close" onClick={() => setConfirmarCups(null)} aria-label="Cerrar"></button>
            </div>
            <div className="modal-sontec-body" style={{ fontSize: '.85rem' }}>
              <div className="alert alert-warning py-2">
                Se actualizarán <strong>{confirmarCups.total} registros</strong> con el CUPS <code>{confirmarCups.codigo_cups}</code>.
                Cada uno conserva su patología, estadio y estado.</div>
              <div className="sec-label">Campos que se igualan</div>
              <ul className="mb-0 ps-3">
                {confirmarCups.campos.map(k => {
                  const distintos = (confirmarCups.valores[CAMPOS_CUPS[k].columna] || []).length;
                  return (
                    <li key={k}><strong>{CAMPOS_CUPS[k].etiqueta}:</strong> {CAMPOS_CUPS[k].ver(modal[k])}
                      {distintos > 1 && <span className="text-danger"> · hoy hay {distintos} valores distintos en este CUPS</span>}</li>);
                })}
              </ul>
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setConfirmarCups(null)}>Cancelar</button>
              <button className="btn btn-sm btn-success" onClick={() => guardarServicio(confirmarCups.campos)} disabled={guardando}>
                <i className="fas fa-floppy-disk me-1"></i>Guardar en {confirmarCups.total} registros</button>
            </div>
          </div>
        </div>
      )}

      {/* ─────────── Diálogo de eliminar / inactivar ─────────── */}
      {confirmar && (
        <div className="modal-backdrop-sontec">
          <div className="modal-sontec" style={{ maxWidth: 460 }} role="alertdialog" aria-modal="true">
            <div className="modal-sontec-head">
              <strong><i className={`fas ${confirmar.en_uso > 0 ? 'fa-ban' : 'fa-trash'} me-2`}></i>
                {confirmar.en_uso > 0 ? 'Inactivar' : 'Eliminar'} {svc ? 'servicio' : 'medicamento'}</strong>
              <button className="btn-close" onClick={() => setConfirmar(null)} aria-label="Cerrar"></button>
            </div>
            <div className="modal-sontec-body" style={{ fontSize: '.85rem' }}>
              <p className="mb-2"><code>{svc ? confirmar.codigo_cups : confirmar.codigo_cum}</code> · {svc ? confirmar.descripcion : confirmar.nombre}</p>
              {confirmar.en_uso > 0
                ? <div className="alert alert-warning py-2 mb-0">Se usa en <strong>{confirmar.en_uso} nota(s) técnica(s)</strong>, así que
                    <strong> no se borra</strong>: quedará <strong>inactivo</strong> y no podrá agregarse a NT nuevas. Las NT existentes no cambian.</div>
                : <div className="alert alert-danger py-2 mb-0">No está en uso. Se <strong>eliminará definitivamente</strong> del catálogo.</div>}
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setConfirmar(null)}>Cancelar</button>
              <button className={`btn btn-sm ${confirmar.en_uso > 0 ? 'btn-warning' : 'btn-danger'}`} onClick={confirmarEliminar}>
                <i className={`fas ${confirmar.en_uso > 0 ? 'fa-ban' : 'fa-trash'} me-1`}></i>
                {confirmar.en_uso > 0 ? 'Inactivar' : 'Eliminar'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// Fila de "sin resultados" con opción de limpiar filtros
function FilaVacia({ cols, hayFiltros, limpiar, texto }) {
  return (
    <tr><td colSpan={cols} className="text-center py-4 text-muted">
      <i className="fas fa-box-open fa-2x d-block mb-2 opacity-25"></i>
      {texto || (hayFiltros ? 'Ningún registro coincide con los filtros.' : 'Sin registros.')}
      {hayFiltros && <div className="mt-2"><button className="btn btn-sm btn-outline-secondary" onClick={limpiar}>
        <i className="fas fa-eraser me-1"></i>Limpiar filtros</button></div>}
    </td></tr>
  );
}
