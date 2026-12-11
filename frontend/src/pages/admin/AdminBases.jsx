import { useState, useEffect, useCallback, useRef } from 'react';
// (plantillaColumnas ya no se usa aquí: la lista de columnas se reemplazó por un texto informativo)
// procesarCarga: «Cargar» en 3 pasos informando el avance (reemplaza a subirCarga en esta pantalla)
// (Se quitó «Validar estructura»: la validación completa se hace al pulsar «Cargar»)
// descargarListadoSusceptible: Excel de los usuarios de población objeto que ya están en la susceptible
import { listarCargas, procesarCarga, descargarPlantilla, descargarListadoSusceptible } from '../../api/admin';

export default function AdminBases() {
  const [cargas, setCargas] = useState([]);
  const [tipo, setTipo] = useState('susceptible');
  const [file, setFile] = useState(null);
  const [subiendo, setSubiendo] = useState(false);
  const [resultado, setResultado] = useState(null);   // resultado de "Cargar" (para el modal)
  const [modalAbierto, setModalAbierto] = useState(false);
  const [msg, setMsg] = useState('');
  // Avance de «Cargar»: { fase: 'subida'|'proceso'|'fin', subida, paso, porcentaje, mensaje,
  //                      estado: 'corriendo'|'ok'|'error', pasoFallido }
  const [avance, setAvance] = useState(null);
  // Candado contra la doble carga: se marca al instante (el estado de React tarda un render)
  const enCurso = useRef(false);

  const cargar = useCallback(() => { listarCargas().then(r => r.success && setCargas(r.data)); }, []);
  useEffect(() => { cargar(); }, [cargar]);
  // Otro tipo u otro archivo: se limpia la barra de avance de la carga anterior
  useEffect(() => { setAvance(null); }, [tipo, file]);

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

  // «Cargar»: el backend valida en 3 pasos (estructura → datos → cruce con la base) e inserta
  // SOLO si los 3 pasan. Mientras tanto se muestra la barra con el avance real que informa.
  async function subir() {
    if (!file) { setMsg('Selecciona un archivo .xlsx'); return; }
    if (enCurso.current) return;                       // evita la doble carga
    enCurso.current = true;
    setSubiendo(true); setMsg(''); setResultado(null);
    setAvance({ fase: 'subida', subida: 0, paso: 0, porcentaje: 0, estado: 'corriendo',
                mensaje: 'Enviando el archivo…' });
    try {
      const r = await procesarCarga(tipo, file, {
        // Avance de la subida (solo mientras el servidor no haya empezado a procesar)
        onSubida: (p) => setAvance(a => (a?.fase === 'subida'
          ? { ...a, subida: p, mensaje: p < 100 ? `Enviando el archivo… ${p} %` : 'Archivo enviado. Iniciando la validación…' }
          : a)),
        // Avance real del proceso: paso actual, porcentaje y mensaje (filas validadas, lotes insertados…)
        onAvance: (d) => setAvance(a => ({ ...a, fase: 'proceso', paso: d.paso, porcentaje: d.porcentaje,
                                           mensaje: d.mensaje })),
      });
      const data = r.data;
      if (data?.tipo === 'resultado') {
        // El resultado (éxito o reporte de errores) se muestra SIEMPRE en el modal
        setResultado({ ...data, _mensaje: r.message });
        setModalAbierto(true);
        setAvance(a => ({ ...a, fase: 'fin', estado: data.cargado ? 'ok' : 'error', pasoFallido: data.paso_fallido,
                          porcentaje: data.cargado ? 100 : a.porcentaje, mensaje: r.message }));
        if (data.cargado) cargar();   // refrescar historial si se cargó
      } else {
        // Error antes de empezar (permiso, tipo inválido…) o inesperado durante la carga
        setAvance(a => ({ ...a, fase: 'fin', estado: 'error', mensaje: r.message }));
        setMsg(r.message);
      }
    } catch (e) {
      setAvance(a => (a ? { ...a, fase: 'fin', estado: 'error', mensaje: 'No se completó la carga.' } : a));
      setMsg(mensajeError(e));
    } finally {
      enCurso.current = false;
      setSubiendo(false);
    }
  }

  return (
    <div>
      <div className="card p-3 mb-2">
        <h5 className="fw-bold mb-2"><i className="fas fa-database me-2 text-secondary"></i>Carga de Bases de Población</h5>

        {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}

        <div className="d-flex gap-2 flex-wrap align-items-end">
          <div><label className="form-label-xs">Tipo de base</label>
            {/* Tipo y archivo bloqueados mientras se carga (cambiar el archivo a mitad haría fallar la subida) */}
            <select className="form-select form-select-sm" value={tipo} onChange={e => setTipo(e.target.value)} style={{ width: 200 }}
                    disabled={subiendo}>
              <option value="susceptible">Población Susceptible</option>
              <option value="objeto">Población Objeto</option>
              <option value="medicamentos">Medicamentos</option>
            </select></div>
          <div><label className="form-label-xs">Archivo Excel (.xlsx)</label>
            <input type="file" accept=".xlsx" className="form-control form-control-sm" style={{ width: 300 }}
                   onChange={e => setFile(e.target.files[0])} disabled={subiendo} /></div>
          <button className="btn btn-sm btn-outline-secondary" onClick={descargar}>
            <i className="fas fa-file-excel me-1"></i>Descargar plantilla</button>
          {/* (Se quitó «Validar estructura»: «Cargar» valida la estructura en su paso 1)
              Deshabilitado mientras corre: no se permite la doble carga */}
          <button className="btn btn-sm btn-success" onClick={subir} disabled={subiendo}>
            {subiendo ? <span className="spinner-border spinner-border-sm me-1"></span> : <i className="fas fa-upload me-1"></i>}
            {subiendo ? 'Cargando…' : 'Cargar'}</button>
        </div>

        {/* Texto informativo sobre la plantilla (reemplaza la lista de columnas en badges).
            El nombre del archivo sigue al tipo de base seleccionado: plantilla_susceptible / plantilla_objeto */}
        <div className="mt-2 small text-muted">
          <i className="fas fa-circle-info me-1"></i>
          Use <strong>Descargar plantilla</strong> para obtener <code>plantilla_{tipo}.xlsx</code> y diligénciela
          sin modificar los encabezados (mismas columnas y mismo orden). Al pulsar <strong>Cargar</strong> el archivo
          se valida en 3 pasos —estructura, datos y cruce con la base de datos— y solo si los 3 pasan se cargan
          los registros; si hay un error, no se carga ninguno.
          {/* Reglas propias de la población susceptible (estructura oficial de 25 columnas) */}
          {tipo === 'susceptible' && (
            <> Población susceptible: hoja <strong>POB_SUSCEPTIBLE</strong> con las 25 columnas en el orden de la
              plantilla; en <code>desc_tipo_poblacion</code> solo se permite <strong>Indígena</strong> o{' '}
              <strong>No indígena</strong>.</>)}
          {/* Reglas de la población objeto: las mismas de la susceptible en las columnas que comparten,
              más el cruce contra la Población Susceptible en el paso 3 */}
          {tipo === 'objeto' && (
            <> Población objeto: hoja <strong>BASE POBLACÓN OBJETO</strong> con las 19 columnas en el orden de la
              plantilla; se validan con las mismas reglas de la población susceptible (fecha de nacimiento{' '}
              <code>DD/MM/AAAA</code> o <code>AAAA-MM-DD</code>; sexo F/M; área R1, R2, U1 o U2; tipo de población{' '}
              <strong>Indígena</strong> o <strong>No indígena</strong>; régimen S o C; <code>ModalidadPago</code>{' '}
              <strong>Cápita</strong> o <strong>PGP</strong>; el prestador —código, NIT e IPS— debe estar
              registrado). En el paso 3 se cruza con la <strong>Población Susceptible</strong>: un usuario (tipo de
              documento + identificación) que ya esté allí no puede cargarse en Población Objeto. Los registros ya
              cargados sin modalidad se completan con la del archivo (no se duplican).
              Si hay un solo error, no se carga ningún registro.</>)}
          {/* Base de medicamentos: CUMS y ATC sin formato obligatorio; los cruces con los catálogos son advertencias */}
          {tipo === 'medicamentos' && (
            <> Medicamentos: hoja <strong>BASE MEDICAMENTOS</strong> con las 20 columnas en el orden de la plantilla
              (una fila por medicamento entregado en cada <code>FECHA PRESTACION</code>). <code>CODIGO CUMS</code> y{' '}
              <code>CODIGO ATC</code> son obligatorios, sin formato fijo (el ATC se guarda en mayúsculas). En el paso 3,
              un CUMS o ATC que no esté en los catálogos es una <strong>advertencia</strong>: se informa, pero no
              impide la carga.</>)}
        </div>

        {/* Barra de avance de «Cargar» (reemplaza el aviso «Validando y procesando el archivo…»).
            Queda visible al terminar, con el paso en que se detuvo o el 100 %. */}
        {avance && <BarraAvanceCarga avance={avance} />}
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

// ─── Barra de avance de «Cargar» ───
// Marcas del proceso: los 3 pasos de validación y la inserción («Carga», al cierre del paso 3).
// `paso` coincide con el que informa el backend (4 = inserción de los registros).
const MARCAS_CARGA = [
  { paso: 1, titulo: 'Paso 1', detalle: 'Estructura' },
  { paso: 2, titulo: 'Paso 2', detalle: 'Datos' },
  { paso: 3, titulo: 'Paso 3', detalle: 'Cruce con la BD' },
  { paso: 4, titulo: 'Carga', detalle: 'Registros' },
];
// La subida del archivo ocupa el primer 5 % de la barra; el proceso del backend, el 95 % restante
const PESO_SUBIDA = 5;

// Estado de cada marca: ok (terminada), actual (en curso), error (se detuvo ahí) o pendiente
function estadoMarca(paso, a) {
  if (a.estado === 'ok') return 'ok';
  // Si el backend informó en qué paso falló, se usa ese; si no (error de red o interno), el último en curso
  const detenido = a.estado === 'error' ? (a.pasoFallido || a.paso || 1) : null;
  if (detenido) return paso < detenido ? 'ok' : paso === detenido ? 'error' : 'pendiente';
  return paso < a.paso ? 'ok' : paso === a.paso ? 'actual' : 'pendiente';
}

/**
 * Barra de avance REAL de la carga: el porcentaje y el mensaje vienen del backend (filas leídas,
 * filas validadas, filas cruzadas, lotes insertados). Muestra el paso actual y, al final, el 100 %
 * o el paso en que se detuvo (en rojo).
 */
function BarraAvanceCarga({ avance }) {
  const pct = avance.estado === 'ok' ? 100
    : avance.fase === 'subida' ? (avance.subida * PESO_SUBIDA) / 100
    : PESO_SUBIDA + (avance.porcentaje * (100 - PESO_SUBIDA)) / 100;
  const corriendo = avance.estado === 'corriendo';
  return (
    <div className="carga-avance mt-2" role="status" aria-live="polite">
      <ol className="carga-pasos">
        {MARCAS_CARGA.map(m => {
          const e = estadoMarca(m.paso, avance);
          return (
            <li key={m.paso} className={`carga-paso ${e}`}>
              <span className="carga-paso-icono">
                {e === 'ok' ? <i className="fas fa-check"></i>
                  : e === 'error' ? <i className="fas fa-xmark"></i>
                  : e === 'actual' ? <span className="spinner-border spinner-border-sm"></span>
                  : m.paso <= 3 ? m.paso : <i className="fas fa-database"></i>}
              </span>
              <span className="carga-paso-txt"><strong>{m.titulo}</strong><small>{m.detalle}</small></span>
            </li>);
        })}
      </ol>
      <div className="progress carga-barra" role="progressbar" aria-label="Avance de la carga"
           aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
        <div className={`progress-bar${avance.estado === 'error' ? ' error' : ''}${corriendo ? ' progress-bar-striped progress-bar-animated' : ''}`}
             style={{ width: `${pct}%` }}>{Math.round(pct)} %</div>
      </div>
      <div className={`small mt-1 ${avance.estado === 'error' ? 'text-danger' : 'text-muted'}`}>{avance.mensaje}</div>
    </div>
  );
}

// Etiqueta y estilo del estado de cada paso en el modal de resultado
const ESTADO_PASO = {
  validado: { texto: 'Validado', icono: 'fa-circle-check text-success', badge: 'bg-success-subtle text-success border border-success-subtle' },
  con_errores: { texto: 'Con errores', icono: 'fa-circle-xmark text-danger', badge: 'bg-danger-subtle text-danger border border-danger-subtle' },
  no_ejecutado: { texto: 'No ejecutado', icono: 'fa-circle-minus text-muted', badge: 'bg-light text-muted border' },
};

// Máximo de filas que se DIBUJAN en cada tabla del modal: con archivos grandes (p. ej. recargar
// 100.000 filas, todas duplicadas) pintarlas todas congela el navegador. El CSV trae TODAS.
const MAX_FILAS_TABLA = 1000;

// Aviso bajo la tabla cuando hay más filas de las que se muestran (`boton`: el botón de descarga de esa tabla)
function AvisoRecorte({ total, boton = 'Descargar CSV' }) {
  if (total <= MAX_FILAS_TABLA) return null;
  return (
    <div className="small text-muted mt-1">
      <i className="fas fa-circle-info me-1"></i>
      Se muestran las primeras {MAX_FILAS_TABLA.toLocaleString('es-CO')} de {total.toLocaleString('es-CO')}.
      Use <strong>{boton}</strong> para verlas todas.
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
 * Población objeto: además, el resumen del paso 3 y los usuarios que ya están en la Población Susceptible.
 * Base de medicamentos: errores (bloquean la carga) separados de las advertencias (no la bloquean).
 */
function ModalResultadoCarga({ resultado, onCerrar }) {
  const cargado = !!resultado.cargado;
  const errores = resultado.errores || [];
  const duplicados = resultado.duplicados || [];
  const cambios = resultado.cambios_ips || [];
  const resumen = resultado.resumen;
  // Solo población objeto (y solo si se ejecutó el paso 3): usuarios ya en la susceptible y resumen del cruce
  const enSus = resultado.en_susceptible || [];
  const resumenCruce = resultado.resumen_cruce;
  // Solo base de medicamentos: advertencias del paso 3 (CUMS / ATC fuera de los catálogos), que NO bloquean
  const esMed = Array.isArray(resultado.advertencias);
  const advertencias = resultado.advertencias || [];
  // Duplicados de medicamentos: se identifican también por fecha de prestación y CUMS
  const dupMed = duplicados.some(d => d.codigo_cum);

  // Pestaña inicial: si no se cargó, mostrar errores; si se cargó, el resumen
  const [tab, setTab] = useState(cargado ? 'resumen' : 'errores');
  const [descargando, setDescargando] = useState(false);
  const [msgDescarga, setMsgDescarga] = useState('');

  // «Descargar listado (Excel)»: los usuarios que ya están en la Población Susceptible, para depurar el archivo
  async function descargarListado() {
    setDescargando(true); setMsgDescarga('');
    try {
      const resp = await descargarListadoSusceptible(enSus);
      const url = window.URL.createObjectURL(new Blob([resp.data]));
      const a = document.createElement('a');
      a.href = url; a.download = 'usuarios_en_poblacion_susceptible.xlsx';
      document.body.appendChild(a); a.click(); a.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      setMsgDescarga('No se pudo descargar el listado: ' + (e.message || ''));
    } finally {
      setDescargando(false);
    }
  }

  // Reporte de validación (CSV): los errores y, en la base de medicamentos, también las advertencias,
  // cada una con su tipo
  function descargarReporte() {
    const campos = [{ key: 'fila', label: 'Fila' }, { key: 'columna', label: 'Columna' },
                    { key: 'valor', label: 'Valor' }, { key: 'motivo', label: 'Motivo' }];
    if (!esMed) { descargarCSV('errores_validacion.csv', campos, errores); return; }
    descargarCSV('errores_validacion.csv', [{ key: 'tipo', label: 'Tipo' }, ...campos],
      [...errores.map(e => ({ ...e, tipo: 'Error (bloquea la carga)' })),
       ...advertencias.map(a => ({ ...a, tipo: 'Advertencia (no bloquea)' }))]);
  }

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

          {/* Estado de cada uno de los 3 pasos y de la carga */}
          {resultado.pasos?.length > 0 && (
            <ul className="carga-resultado-pasos list-unstyled mb-2">
              {resultado.pasos.map(p => {
                const e = ESTADO_PASO[p.estado] || ESTADO_PASO.no_ejecutado;
                return (
                  <li key={p.paso}>
                    <i className={`fas ${e.icono} me-2`}></i>
                    <strong>Paso {p.paso}</strong> · {p.nombre}
                    <span className={`badge ms-auto ${e.badge}`}>
                      {e.texto}{p.estado === 'con_errores' && p.errores ? ` (${p.errores.toLocaleString('es-CO')})` : ''}
                    </span>
                  </li>);
              })}
              <li>
                <i className={`fas me-2 ${cargado ? 'fa-database text-success' : 'fa-ban text-muted'}`}></i>
                <strong>Carga</strong> ·{' '}
                {cargado
                  ? <>aceptada: {Number(resultado.filas_ok || 0).toLocaleString('es-CO')} registro(s) con id_carga <strong>{resultado.id_carga}</strong></>
                  : 'no se cargó ningún registro'}
                <span className={`badge ms-auto ${cargado ? ESTADO_PASO.validado.badge : ESTADO_PASO.no_ejecutado.badge}`}>
                  {cargado ? 'Cargado' : 'Sin cargar'}</span>
              </li>
            </ul>)}

          {/* Base de medicamentos: errores (bloquean la carga) separados de las advertencias (no la bloquean) */}
          {esMed && (
            <div className="row g-2 mb-2">
              {[['Errores (bloquean la carga)', errores.length, '#dc3545'],
                ['Advertencias (no bloquean)', advertencias.length, '#fd7e14']].map(([lbl, val, col]) => (
                <div className="col-6" key={lbl}>
                  <div className="metric-card text-center">
                    <div className="metric-val" style={{ color: col }}>{Number(val || 0).toLocaleString('es-CO')}</div>
                    <div className="metric-lbl">{lbl}</div>
                  </div>
                </div>))}
            </div>)}

          {/* Población objeto: resumen del paso 3 (cruce con la base de datos y con la Población Susceptible) */}
          {resumenCruce && (
            <>
              <div className="small text-muted mb-1">Paso 3 · Cruce con la base de datos</div>
              <div className="row g-2 mb-2">
                {[['Total de filas', resumenCruce.total_filas, '#3d4a5c'],
                  ['Filas válidas', resumenCruce.filas_validas, '#198754'],
                  ['En Población Susceptible', resumenCruce.en_susceptible, '#dc3545'],
                  ['Otros errores', resumenCruce.otros_errores, '#fd7e14']].map(([lbl, val, col]) => (
                  <div className="col-6 col-md-3" key={lbl}>
                    <div className="metric-card text-center">
                      <div className="metric-val" style={{ color: col }}>{Number(val || 0).toLocaleString('es-CO')}</div>
                      <div className="metric-lbl">{lbl}</div>
                    </div>
                  </div>))}
              </div>
            </>)}

          {/* Pestañas */}
          <ul className="nav nav-tabs nt-tabs mb-2">
            {cargado && <li className="nav-item"><Chip activa={tab === 'resumen'} onClick={() => setTab('resumen')}>Resumen</Chip></li>}
            {errores.length > 0 && <li className="nav-item"><Chip activa={tab === 'errores'} onClick={() => setTab('errores')} n={errores.length} color="danger">Errores</Chip></li>}
            {advertencias.length > 0 && <li className="nav-item"><Chip activa={tab === 'adv'} onClick={() => setTab('adv')} n={advertencias.length} color="warning">Advertencias</Chip></li>}
            {enSus.length > 0 && <li className="nav-item"><Chip activa={tab === 'sus'} onClick={() => setTab('sus')} n={enSus.length} color="danger">En Población Susceptible</Chip></li>}
            <li className="nav-item"><Chip activa={tab === 'dup'} onClick={() => setTab('dup')} n={duplicados.length} color="warning">Duplicados</Chip></li>
            {/* (Base de medicamentos: no aplica «cambio de IPS») */}
            {!esMed && <li className="nav-item"><Chip activa={tab === 'ips'} onClick={() => setTab('ips')} n={cambios.length} color="info">Cambios de IPS</Chip></li>}
          </ul>

          {/* RESUMEN */}
          {tab === 'resumen' && resumen && (
            <div className="row g-2">
              {[['Total archivo', resumen.total, '#3d4a5c'],
                ['Cargados', resumen.cargados, '#198754'],
                ['Duplicados omitidos', resumen.omitidos_duplicado, '#fd7e14'],
                esMed ? ['Advertencias', advertencias.length, '#fd7e14']
                      : ['Cambios de IPS', resumen.cambios_ips, '#0d6efd']].map(([lbl, val, col]) => (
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
                <span className="small text-muted">
                  {/* Paso en que se detuvo la validación (los siguientes no se ejecutaron) */}
                  {resultado.paso_fallido && <>Errores del <strong>paso {resultado.paso_fallido}</strong>. </>}
                  Corrige estos errores; con uno o más, no se carga nada.</span>
                {errores.length > 0 && (
                  <button className="btn btn-xs btn-outline-danger ms-auto" onClick={descargarReporte}>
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

          {/* ADVERTENCIAS (base de medicamentos): se informan, pero NO bloquean la carga */}
          {tab === 'adv' && (
            <>
              <div className="d-flex mb-1">
                <span className="small text-muted">
                  Advertencias del <strong>paso 3</strong>: el CUMS o el ATC no está en los catálogos. No impiden la
                  carga; revíselas.</span>
                <button className="btn btn-xs btn-outline-warning ms-auto" onClick={descargarReporte}>
                  <i className="fas fa-file-csv me-1"></i>Descargar CSV
                </button>
              </div>
              <div className="tbl-scroll" style={{ maxHeight: 360 }}>
                <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 620 }}>
                  <thead><tr><th style={{ width: 60 }}>Fila</th><th style={{ width: 150 }}>Columna</th>
                    <th style={{ width: 170 }}>Valor</th><th>Motivo</th></tr></thead>
                  <tbody>
                    {advertencias.slice(0, MAX_FILAS_TABLA).map((a, i) => (
                      <tr key={i}>
                        <td className="text-center">{a.fila}</td>
                        <td><span className="badge bg-warning-subtle text-warning-emphasis border border-warning-subtle">{a.columna}</span></td>
                        <td title={a.valor} style={{ maxWidth: 170, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}><code>{a.valor || '—'}</code></td>
                        <td>{a.motivo}</td>
                      </tr>))}
                  </tbody>
                </table>
              </div>
              <AvisoRecorte total={advertencias.length} />
            </>
          )}

          {/* USUARIOS QUE YA ESTÁN EN LA POBLACIÓN SUSCEPTIBLE (población objeto) */}
          {tab === 'sus' && (
            <>
              <div className="d-flex mb-1 align-items-center">
                <span className="small text-muted">
                  Estos usuarios ya están en la base de <strong>Población Susceptible</strong> y no deben cargarse en
                  Población Objeto. Quítelos del archivo y vuelva a cargarlo.</span>
                <button className="btn btn-xs btn-outline-danger ms-auto" onClick={descargarListado} disabled={descargando}>
                  {descargando ? <span className="spinner-border spinner-border-sm me-1"></span> : <i className="fas fa-file-excel me-1"></i>}
                  Descargar listado (Excel)
                </button>
              </div>
              {msgDescarga && <div className="alert alert-warning py-1 px-2 mb-1" style={{ fontSize: '.75rem' }}>{msgDescarga}</div>}
              <div className="tbl-scroll" style={{ maxHeight: 360 }}>
                <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 720 }}>
                  <thead><tr><th style={{ width: 60 }}>Fila</th><th style={{ width: 90 }}>Tipo doc.</th><th>Identificación</th>
                    <th>Nombre</th><th>Prestador en Población Susceptible</th></tr></thead>
                  <tbody>
                    {enSus.slice(0, MAX_FILAS_TABLA).map((u, i) => (
                      <tr key={i}>
                        <td className="text-center">{u.fila}</td>
                        <td>{u.tipo_id}</td>
                        <td><code>{u.identificacion}</code></td>
                        <td>{u.nombre}</td>
                        <td><span className="d-block">{u.razon_social || '—'}</span><small className="text-muted">{u.cod_habilitacion}</small></td>
                      </tr>))}
                  </tbody>
                </table>
              </div>
              <AvisoRecorte total={enSus.length} boton="Descargar listado (Excel)" />
            </>
          )}

          {/* DUPLICADOS */}
          {tab === 'dup' && (
            <>
              <div className="d-flex mb-1">
                <span className="small text-muted">
                  {dupMed
                    ? 'Coinciden en usuario + fecha de prestación + CUMS + cod. habilitación: no se cargaron.'
                    : 'Coinciden en identificación + departamento + municipio + cod. habilitación: no se cargaron.'}</span>
                {duplicados.length > 0 && (
                  <button className="btn btn-xs btn-outline-warning ms-auto"
                          onClick={() => descargarCSV('duplicados.csv',
                            [{ key: 'fila', label: 'Fila' }, { key: 'identificacion', label: 'Identificación' },
                             { key: 'departamento', label: 'Departamento' }, { key: 'municipio', label: 'Municipio' },
                             { key: 'cod_habilitacion', label: 'CODHABILITA' },
                             ...(dupMed ? [{ key: 'fecha_prestacion', label: 'Fecha prestación' },
                                           { key: 'codigo_cum', label: 'CODIGO CUMS' }] : [])], duplicados)}>
                    <i className="fas fa-file-csv me-1"></i>Descargar CSV
                  </button>)}
              </div>
              <div className="tbl-scroll" style={{ maxHeight: 360 }}>
                <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 620 }}>
                  <thead><tr><th>Fila</th><th>Identificación</th><th>Departamento</th><th>Municipio</th><th>CODHABILITA</th>
                    {dupMed && <><th>Fecha prestación</th><th>CUMS</th></>}</tr></thead>
                  <tbody>
                    {duplicados.length === 0
                      ? <tr><td colSpan={5} className="text-center py-3 text-muted">Sin duplicados exactos.</td></tr>
                      : duplicados.slice(0, MAX_FILAS_TABLA).map((d, i) => (
                        <tr key={i}><td className="text-center">{d.fila}</td><td><code>{d.identificacion}</code></td>
                          <td>{d.departamento}</td><td>{d.municipio}</td><td>{d.cod_habilitacion}</td>
                          {dupMed && <><td>{d.fecha_prestacion}</td><td><code>{d.codigo_cum}</code></td></>}</tr>))}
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
