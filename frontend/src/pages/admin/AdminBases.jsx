import { useState, useEffect, useCallback } from 'react';
// (plantillaColumnas ya no se usa aquí: la lista de columnas se reemplazó por un texto informativo)
import { listarCargas, subirCarga, validarCarga, descargarPlantilla } from '../../api/admin';

export default function AdminBases() {
  const [cargas, setCargas] = useState([]);
  const [tipo, setTipo] = useState('susceptible');
  const [file, setFile] = useState(null);
  const [subiendo, setSubiendo] = useState(false);
  const [validando, setValidando] = useState(false);
  const [reporte, setReporte] = useState(null);       // resultado de "Validar estructura"
  const [resultado, setResultado] = useState(null);   // resultado de "Cargar" (para el modal)
  const [modalAbierto, setModalAbierto] = useState(false);
  const [msg, setMsg] = useState('');

  const cargar = useCallback(() => { listarCargas().then(r => r.success && setCargas(r.data)); }, []);
  useEffect(() => { cargar(); }, [cargar]);
  useEffect(() => { setReporte(null); }, [tipo, file]);

  // Descarga la plantilla Excel con los encabezados del tipo seleccionado
  async function descargar() {
    try {
      const resp = await descargarPlantilla(tipo);
      const url = window.URL.createObjectURL(new Blob([resp.data]));
      const a = document.createElement('a');
      a.href = url; a.download = `plantilla_${tipo}.xlsx`;
      document.body.appendChild(a); a.click(); a.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) { setMsg('No se pudo descargar la plantilla: ' + (e.message || '')); }
  }

  // Traduce errores de red/subida a un mensaje claro. ERR_UPLOAD_FILE_CHANGED
  // ocurre cuando el archivo se modificó en disco después de seleccionarlo.
  function mensajeError(e) {
    const m = e.response?.data?.message || e.message || '';
    if (/upload_file_changed|network error/i.test(m) || e.code === 'ERR_NETWORK') {
      return 'El archivo cambió o se cerró después de seleccionarlo. '
           + 'Vuelve a elegirlo con "Archivo Excel" y reintenta (no lo tengas abierto en Excel).';
    }
    return m;
  }

  async function validar() {
    if (!file) { setMsg('Selecciona un archivo .xlsx'); return; }
    setValidando(true); setMsg(''); setReporte(null);
    try {
      const r = await validarCarga(tipo, file);
      setReporte(r.data);
      if (!r.success) setMsg(r.message);
    } catch (e) { setMsg(mensajeError(e)); }
    finally { setValidando(false); }
  }

  async function subir() {
    if (!file) { setMsg('Selecciona un archivo .xlsx'); return; }
    setSubiendo(true); setMsg(''); setResultado(null);
    try {
      const r = await subirCarga(tipo, file);
      // El resultado (éxito o reporte de errores) se muestra SIEMPRE en el modal
      const data = { ...(r.data || {}), _mensaje: r.message };
      setResultado(data);
      setModalAbierto(true);
      if (data.cargado) cargar();   // refrescar historial si se cargó
    } catch (e) { setMsg(mensajeError(e)); }
    finally { setSubiendo(false); }
  }

  return (
    <div>
      <div className="card p-3 mb-2">
        <h5 className="fw-bold mb-2"><i className="fas fa-database me-2 text-secondary"></i>Carga de Bases de Población</h5>

        {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}

        <div className="d-flex gap-2 flex-wrap align-items-end">
          <div><label className="form-label-xs">Tipo de base</label>
            <select className="form-select form-select-sm" value={tipo} onChange={e => setTipo(e.target.value)} style={{ width: 200 }}>
              <option value="susceptible">Población Susceptible</option>
              <option value="objeto">Población Objeto</option>
            </select></div>
          <div><label className="form-label-xs">Archivo Excel (.xlsx)</label>
            <input type="file" accept=".xlsx" className="form-control form-control-sm" style={{ width: 300 }}
                   onChange={e => setFile(e.target.files[0])} /></div>
          <button className="btn btn-sm btn-outline-secondary" onClick={descargar}>
            <i className="fas fa-file-excel me-1"></i>Descargar plantilla</button>
          <button className="btn btn-sm btn-outline-primary" onClick={validar} disabled={validando || !file}>
            <i className="fas fa-list-check me-1"></i>{validando ? 'Validando…' : 'Validar estructura'}</button>
          <button className="btn btn-sm btn-success" onClick={subir} disabled={subiendo || (reporte && !reporte.valido)}>
            <i className="fas fa-upload me-1"></i>{subiendo ? 'Procesando…' : 'Cargar'}</button>
        </div>

        {/* Texto informativo sobre la plantilla (reemplaza la lista de columnas en badges).
            El nombre del archivo sigue al tipo de base seleccionado: plantilla_susceptible / plantilla_objeto */}
        <div className="mt-2 small text-muted">
          <i className="fas fa-circle-info me-1"></i>
          Use <strong>Descargar plantilla</strong> para obtener <code>plantilla_{tipo}.xlsx</code>, diligénciela
          sin modificar los encabezados, valide la estructura y luego cárguela.
          {/* Reglas propias de la población objeto (validación estricta en el backend) */}
          {tipo === 'objeto' && (
            <> Población objeto: hoja <strong>BASE POBLACÓN OBJETO</strong> con las 18 columnas en el orden de la
              plantilla; fecha de nacimiento en formato <code>dd/mm/aaaa</code>; sexo F/M; área R1, R2, U1 o U2;
              régimen S o C; el prestador (código, NIT e IPS) debe estar registrado. Si hay un solo error, no se
              carga ningún registro.</>)}
        </div>

        {/* Resultado de la validación */}
        {reporte && (
          <div className={'alert mt-2 py-2 ' + (reporte.valido ? 'alert-success' : 'alert-danger')} style={{ fontSize: '.78rem' }}>
            <strong>
              <i className={'me-1 fas ' + (reporte.valido ? 'fa-circle-check' : 'fa-circle-xmark')}></i>
              {reporte.valido ? 'Estructura válida — puedes cargar.' : 'Estructura inválida — corrige el archivo.'}
            </strong>
            {reporte.requeridas_faltantes?.length > 0 && (
              <div className="mt-1">Faltan obligatorias: {reporte.requeridas_faltantes.map(c => <span key={c} className="badge bg-danger me-1">{c}</span>)}</div>)}
            {/* Población objeto: detalle de la estructura (columna fuera de orden, faltante o sobrante) */}
            {reporte.errores_estructura?.length > 0 && (
              <ul className="mb-0 mt-1 ps-3">
                {reporte.errores_estructura.map((e, i) => (
                  <li key={i}><strong>{e.columna}</strong>{e.valor ? <> (<code>{e.valor}</code>)</> : null}: {e.motivo}</li>))}
              </ul>)}
            <div className="mt-1">Reconocidas: {reporte.columnas_reconocidas.map(c => <span key={c} className="badge bg-success me-1">{c}</span>)}</div>
            {reporte.columnas_faltantes?.length > 0 && (
              <div className="mt-1 text-muted">Opcionales no incluidas: {reporte.columnas_faltantes.join(', ')}</div>)}
            {reporte.columnas_no_reconocidas?.length > 0 && (
              <div className="mt-1 text-muted">Columnas que se ignorarán: {reporte.columnas_no_reconocidas.join(', ')}</div>)}
            {reporte.advertencias?.length > 0 && (
              <div className="mt-2">
                <span className="text-warning fw-semibold"><i className="fas fa-triangle-exclamation me-1"></i>Advertencias de datos:</span>
                <ul className="mb-0 mt-1 ps-3">
                  {reporte.advertencias.map((a, i) => <li key={i}>{a}</li>)}
                </ul>
              </div>)}
          </div>
        )}

        {/* Indicador de carga mientras se valida/procesa el archivo */}
        {subiendo && (
          <div className="alert alert-info mt-2 py-2 d-flex align-items-center gap-2" style={{ fontSize: '.8rem' }}>
            <span className="spinner-border spinner-border-sm"></span>
            Validando y procesando el archivo…
          </div>
        )}
      </div>

      {/* Modal con el resultado de la carga */}
      {modalAbierto && resultado && (
        <ModalResultadoCarga resultado={resultado} onCerrar={() => setModalAbierto(false)} />
      )}

      <div className="card p-3">
        <strong className="mb-2" style={{ fontSize: '.82rem' }}>Historial de cargas</strong>
        <div className="tbl-scroll">
          <table className="table table-hover s-tbl" style={{ minWidth: 820 }}>
            <thead><tr><th>#</th><th>Tipo</th><th>Archivo</th><th>Total</th><th>OK</th><th>Error</th><th>Estado</th><th>Fecha</th><th>Usuario</th></tr></thead>
            <tbody>
              {cargas.map(c => (
                <tr key={c.id}>
                  <td>{c.id}</td><td>{c.tipo_base}</td>
                  <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{c.nombre_archivo}</td>
                  <td className="text-center">{c.total_filas}</td>
                  <td className="text-center text-success">{c.filas_ok}</td>
                  <td className="text-center text-danger">{c.filas_error}</td>
                  <td><span className="badge bg-light text-dark border">{c.estado}</span></td>
                  <td>{c.created_at ? String(c.created_at).substring(0, 19).replace('T', ' ') : '—'}</td>
                  <td>{c.usuario || '—'}</td>
                </tr>
              ))}
              {cargas.length === 0 && <tr><td colSpan={9} className="text-center py-4 text-muted">Sin cargas registradas</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

// Máximo de filas que se DIBUJAN en cada tabla del modal: con archivos grandes (p. ej. recargar
// 100.000 filas, todas duplicadas) pintarlas todas congela el navegador. El CSV trae TODAS.
const MAX_FILAS_TABLA = 1000;

// Aviso bajo la tabla cuando hay más filas de las que se muestran
function AvisoRecorte({ total }) {
  if (total <= MAX_FILAS_TABLA) return null;
  return (
    <div className="small text-muted mt-1">
      <i className="fas fa-circle-info me-1"></i>
      Se muestran las primeras {MAX_FILAS_TABLA.toLocaleString('es-CO')} de {total.toLocaleString('es-CO')}.
      Use <strong>Descargar CSV</strong> para verlas todas.
    </div>
  );
}

// ─── Utilidad: descarga una lista de objetos como CSV ───
function descargarCSV(nombre, encabezados, filas) {
  const data = [encabezados.map(h => h.label),
    ...filas.map(r => encabezados.map(h => r[h.key]))];
  const csv = data.map(row => row.map(c => `"${String(c ?? '').replace(/"/g, '""')}"`).join(';')).join('\n');
  const url = window.URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url; a.download = nombre;
  document.body.appendChild(a); a.click(); a.remove();
  window.URL.revokeObjectURL(url);
}

/**
 * Modal con el resultado de la carga: resumen (verde si exitosa), errores,
 * duplicados exactos omitidos y cambios de IPS. Organizado en pestañas.
 */
function ModalResultadoCarga({ resultado, onCerrar }) {
  const cargado = !!resultado.cargado;
  const errores = resultado.errores || [];
  const duplicados = resultado.duplicados || [];
  const cambios = resultado.cambios_ips || [];
  const resumen = resultado.resumen;

  // Pestaña inicial: si no se cargó, mostrar errores; si se cargó, el resumen
  const [tab, setTab] = useState(cargado ? 'resumen' : 'errores');

  const Chip = ({ activa, onClick, children, n, color }) => (
    <button className={`nav-link${activa ? ' active' : ''}`} onClick={onClick} type="button">
      {children} {n != null && <span className={`badge ms-1 bg-${color || 'secondary'}`}>{n}</span>}
    </button>
  );

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec lg" onClick={e => e.stopPropagation()} style={{ maxWidth: 900 }}>
        <div className="modal-sontec-head" style={{ background: cargado ? '#f0fff4' : '#fff5f5' }}>
          <strong>
            <i className={`me-2 fas ${cargado ? 'fa-circle-check text-success' : 'fa-circle-xmark text-danger'}`}></i>
            Resultado de la carga
          </strong>
          <button className="btn-close" onClick={onCerrar}></button>
        </div>

        <div className="modal-sontec-body">
          {/* Banner principal */}
          <div className={`alert py-2 ${cargado ? 'alert-success' : 'alert-danger'}`} style={{ fontSize: '.8rem' }}>
            {resultado._mensaje}
          </div>

          {/* Pestañas */}
          <ul className="nav nav-tabs nt-tabs mb-2">
            {cargado && <li className="nav-item"><Chip activa={tab === 'resumen'} onClick={() => setTab('resumen')}>Resumen</Chip></li>}
            {errores.length > 0 && <li className="nav-item"><Chip activa={tab === 'errores'} onClick={() => setTab('errores')} n={errores.length} color="danger">Errores</Chip></li>}
            <li className="nav-item"><Chip activa={tab === 'dup'} onClick={() => setTab('dup')} n={duplicados.length} color="warning">Duplicados</Chip></li>
            <li className="nav-item"><Chip activa={tab === 'ips'} onClick={() => setTab('ips')} n={cambios.length} color="info">Cambios de IPS</Chip></li>
          </ul>

          {/* RESUMEN */}
          {tab === 'resumen' && resumen && (
            <div className="row g-2">
              {[['Total archivo', resumen.total, '#3d4a5c'],
                ['Cargados', resumen.cargados, '#198754'],
                ['Duplicados omitidos', resumen.omitidos_duplicado, '#fd7e14'],
                ['Cambios de IPS', resumen.cambios_ips, '#0d6efd']].map(([lbl, val, col]) => (
                <div className="col-6 col-md-3" key={lbl}>
                  <div className="metric-card text-center">
                    <div className="metric-val" style={{ color: col }}>{Number(val || 0).toLocaleString('es-CO')}</div>
                    <div className="metric-lbl">{lbl}</div>
                  </div>
                </div>))}
              {resultado.id_carga != null && (
                <div className="col-12 mt-1 small text-muted">id_carga generado: <strong>{resultado.id_carga}</strong></div>)}
              {resumen.con_error_insercion > 0 && (
                <div className="col-12 mt-1">
                  <div className="alert alert-warning py-1 px-2 mb-0" style={{ fontSize: '.75rem' }}>
                    <i className="fas fa-triangle-exclamation me-1"></i>
                    {resumen.con_error_insercion} fila(s) no se insertaron por error.
                    {resultado.error_insercion_ejemplo && <> Detalle: <code>{resultado.error_insercion_ejemplo}</code></>}
                  </div>
                </div>)}
            </div>
          )}

          {/* ERRORES */}
          {tab === 'errores' && (
            <>
              <div className="d-flex mb-1">
                <span className="small text-muted">Corrige estos errores; con uno o más, no se carga nada.</span>
                {errores.length > 0 && (
                  <button className="btn btn-xs btn-outline-danger ms-auto"
                          onClick={() => descargarCSV('errores_validacion.csv',
                            [{ key: 'fila', label: 'Fila' }, { key: 'columna', label: 'Columna' },
                             { key: 'valor', label: 'Valor' }, { key: 'motivo', label: 'Motivo' }], errores)}>
                    <i className="fas fa-file-csv me-1"></i>Descargar CSV
                  </button>)}
              </div>
              <div className="tbl-scroll" style={{ maxHeight: 360 }}>
                <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 620 }}>
                  <thead><tr><th style={{ width: 60 }}>Fila</th><th style={{ width: 120 }}>Columna</th>
                    <th style={{ width: 150 }}>Valor</th><th>Motivo</th></tr></thead>
                  <tbody>
                    {errores.length === 0
                      ? <tr><td colSpan={4} className="text-center py-3 text-muted">Sin errores.</td></tr>
                      : errores.slice(0, MAX_FILAS_TABLA).map((e, i) => (
                        <tr key={i}>
                          <td className="text-center">{e.fila}</td>
                          <td><span className="badge bg-danger-subtle text-danger border border-danger-subtle">{e.columna}</span></td>
                          <td title={e.valor} style={{ maxWidth: 150, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}><code>{e.valor || '—'}</code></td>
                          <td>{e.motivo}</td>
                        </tr>))}
                  </tbody>
                </table>
              </div>
              <AvisoRecorte total={errores.length} />
            </>
          )}

          {/* DUPLICADOS */}
          {tab === 'dup' && (
            <>
              <div className="d-flex mb-1">
                <span className="small text-muted">Coinciden en identificación + departamento + municipio + cod. habilitación: no se cargaron.</span>
                {duplicados.length > 0 && (
                  <button className="btn btn-xs btn-outline-warning ms-auto"
                          onClick={() => descargarCSV('duplicados.csv',
                            [{ key: 'fila', label: 'Fila' }, { key: 'identificacion', label: 'Identificación' },
                             { key: 'departamento', label: 'Departamento' }, { key: 'municipio', label: 'Municipio' },
                             { key: 'cod_habilitacion', label: 'CODHABILITA' }], duplicados)}>
                    <i className="fas fa-file-csv me-1"></i>Descargar CSV
                  </button>)}
              </div>
              <div className="tbl-scroll" style={{ maxHeight: 360 }}>
                <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 620 }}>
                  <thead><tr><th>Fila</th><th>Identificación</th><th>Departamento</th><th>Municipio</th><th>CODHABILITA</th></tr></thead>
                  <tbody>
                    {duplicados.length === 0
                      ? <tr><td colSpan={5} className="text-center py-3 text-muted">Sin duplicados exactos.</td></tr>
                      : duplicados.slice(0, MAX_FILAS_TABLA).map((d, i) => (
                        <tr key={i}><td className="text-center">{d.fila}</td><td><code>{d.identificacion}</code></td>
                          <td>{d.departamento}</td><td>{d.municipio}</td><td>{d.cod_habilitacion}</td></tr>))}
                  </tbody>
                </table>
              </div>
              <AvisoRecorte total={duplicados.length} />
            </>
          )}

          {/* CAMBIOS DE IPS */}
          {tab === 'ips' && (
            <>
              <div className="d-flex mb-1">
                <span className="small text-muted">Usuarios ya cargados antes que ahora los maneja otra IPS (sí se cargaron).</span>
                {cambios.length > 0 && (
                  <button className="btn btn-xs btn-outline-info ms-auto"
                          onClick={() => descargarCSV('cambios_ips.csv',
                            [{ key: 'identificacion', label: 'Identificación' },
                             { key: 'cod_anterior', label: 'CODHAB anterior' }, { key: 'razon_anterior', label: 'IPS anterior' },
                             { key: 'cod_nuevo', label: 'CODHAB nuevo' }, { key: 'razon_nuevo', label: 'IPS nueva' }], cambios)}>
                    <i className="fas fa-file-csv me-1"></i>Descargar CSV
                  </button>)}
              </div>
              <div className="tbl-scroll" style={{ maxHeight: 360 }}>
                <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 720 }}>
                  <thead><tr><th>Identificación</th><th>Prestador anterior</th><th></th><th>Prestador nuevo</th></tr></thead>
                  <tbody>
                    {cambios.length === 0
                      ? <tr><td colSpan={4} className="text-center py-3 text-muted">Sin cambios de IPS.</td></tr>
                      : cambios.slice(0, MAX_FILAS_TABLA).map((c, i) => (
                        <tr key={i}>
                          <td><code>{c.identificacion}</code></td>
                          <td><span className="d-block">{c.cod_anterior}</span><small className="text-muted">{c.razon_anterior}</small></td>
                          <td className="text-center text-muted"><i className="fas fa-arrow-right"></i></td>
                          <td><span className="d-block">{c.cod_nuevo}</span><small className="text-muted">{c.razon_nuevo}</small></td>
                        </tr>))}
                  </tbody>
                </table>
              </div>
              <AvisoRecorte total={cambios.length} />
            </>
          )}
        </div>

        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </div>
  );
}
