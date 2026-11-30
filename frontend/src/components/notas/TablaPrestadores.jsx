import { useState, useEffect, useMemo, useCallback } from 'react';
import { prestadoresConNT } from '../../api/notas';
import ModalNotasPrestador from './ModalNotasPrestador';
// Departamento + municipio del catálogo único; normGeo = misma normalización del backend (sin tildes)
import FiltroGeo from '../FiltroGeo';
import { normGeo } from '../../hooks/useGeo';

/**
 * Paso 1 de "Nueva Nota Técnica RCV": tabla de prestadores (public.prestadores)
 * + el número de NT-RCV creadas por prestador. Permite buscar, filtrar (depto,
 * municipio, zona), ordenar y paginar, y crear una NT desde la fila (toma
 * depto/municipio/prestador de esa fila).
 *
 * Diseño igual al listado "Notas Técnicas RCV": una sola tarjeta con título,
 * barra de filtros en una fila y tabla con resaltado al pasar el mouse.
 *
 * Props:
 *   onCrearNT(prestador, modalidad) → inicia la creación de la NT con ese prestador; `modalidad`
 *                        es la del filtro «Modalidad Pago» ('' si no se filtró).
 *   conteos              → { pendiente, asignada, total } de la población (opcional).
 *   onVolver()           → vuelve al listado de NT.
 */

// Etiquetas legibles para los encabezados (si la columna no está, se usa su nombre)
const ETIQUETAS = {
  id: 'ID', codigo_habilitacion: 'Cód. Habilitación', nit: 'NIT', razon_social: 'Razón Social',
  nivel_atencion: 'Nivel', tipo: 'Tipo', departamento: 'Departamento', municipio: 'Municipio',
  direccion: 'Dirección', telefono: 'Teléfono', email: 'Email',
  representante_legal: 'Representante Legal', zona: 'Zona', id_usuario: 'ID Usuario',
  activo: 'Activo', total_nt: 'N.º NT creadas', plantilla: 'Plantilla',
};
// Modalidades de pago de la población (filtro «Modalidad Pago»; mismas opciones del formulario de la NT)
const MODALIDADES = ['Cápita', 'PGP'];
const POR_PAGINA = 10;

// Columnas que NO se muestran en esta vista (siguen existiendo en la BD;
// solo se ocultan aquí). La búsqueda, orden, paginación y "Crear NT" no cambian.
const COLUMNAS_OCULTAS = new Set([
  'nivel_atencion', 'tipo', 'direccion', 'telefono', 'email',
  'representante_legal', 'created_at', 'activo', 'id_usuario',
  'id', 'zona',   // ID y Zona: no se muestran como columnas (el filtro «Zona» también se ocultó)
  'modalidades',  // solo alimenta el filtro «Modalidad Pago»
  'poblacion',    // solo alimenta el resumen «Población: … pendiente · … asignada · … registros»
]);

const num = (n) => Number(n || 0).toLocaleString('es-CO');

export default function TablaPrestadores({ onCrearNT, conteos, onVolver }) {
  const [filas, setFilas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  // Filtros de la barra (como en el listado de NT): departamento, municipio y zona
  const [fDepto, setFDepto] = useState('');
  const [fMun, setFMun] = useState('');
  // Modalidad de pago: prestadores cuya población susceptible tiene registros con esa modalidad
  const [fModalidad, setFModalidad] = useState('');
  const [orden, setOrden] = useState({ col: 'razon_social', dir: 'asc' });
  const [pagina, setPagina] = useState(1);
  const [verNotas, setVerNotas] = useState(null);   // prestador cuyas NT se consultan

  // Prestadores + N.º de NT + población por prestador (base del resumen con filtros).
  // silencioso: recarga sin el indicador «cargando» (al volver a la pestaña).
  const cargarPrestadores = useCallback((silencioso = false) => {
    if (!silencioso) { setCargando(true); setError(''); }
    return prestadoresConNT()
      .then(r => { if (r.success) setFilas(r.data || []); else if (!silencioso) setError(r.message); })
      .catch(e => { if (!silencioso) setError(e.response?.data?.message || e.message); })
      .finally(() => { if (!silencioso) setCargando(false); });
  }, []);
  useEffect(() => {
    cargarPrestadores();
    // Al volver a la pestaña/ventana se recargan las cifras (N.º NT y población asignada/pendiente)
    const alVolver = () => { if (document.visibilityState === 'visible') cargarPrestadores(true); };
    window.addEventListener('focus', alVolver);
    document.addEventListener('visibilitychange', alVolver);
    return () => { window.removeEventListener('focus', alVolver); document.removeEventListener('visibilitychange', alVolver); };
  }, [cargarPrestadores]);

  // Columnas dinámicas: todas las que vengan del backend (prestadores.* + total_nt),
  // excepto las que se ocultan en esta vista (COLUMNAS_OCULTAS).
  const columnas = useMemo(
    () => (filas[0] ? Object.keys(filas[0]).filter(c => !COLUMNAS_OCULTAS.has(c)) : []),
    [filas]);

  // Departamento y municipio vienen del catálogo único (FiltroGeo), no de los datos
  const hayFiltros = q || fDepto || fMun || fModalidad;
  function limpiar() { setQ(''); setFDepto(''); setFMun(''); setFModalidad(''); setPagina(1); }

  // Filtros + búsqueda (en todas las columnas) + ordenamiento
  const procesadas = useMemo(() => {
    const txt = q.trim().toLowerCase();
    let r = filas.filter(p =>
      // Departamento / municipio: comparación sin tildes ni mayúsculas (catálogo «PUERTO ASIS» = dato «Puerto Asís»)
      (!fDepto || normGeo(p.departamento) === normGeo(fDepto)) &&
      (!fMun || normGeo(p.municipio) === normGeo(fMun)) &&
      // Modalidad Pago: el backend envía las modalidades de su población ('Cápita' / 'PGP')
      (!fModalidad || (p.modalidades || []).includes(fModalidad)));
    if (txt) r = r.filter(p => Object.values(p).some(v => String(v ?? '').toLowerCase().includes(txt)));
    const { col, dir } = orden;
    r = [...r].sort((a, b) => {
      const va = a[col], vb = b[col];
      const na = Number(va), nb = Number(vb);
      let cmp;
      if (!isNaN(na) && !isNaN(nb) && va !== '' && vb !== '') cmp = na - nb;
      else cmp = String(va ?? '').localeCompare(String(vb ?? ''), 'es', { numeric: true });
      return dir === 'asc' ? cmp : -cmp;
    });
    return r;
  }, [filas, q, orden, fDepto, fMun, fModalidad]);

  // Resumen de población de los MISMOS prestadores que muestra la tabla (búsqueda, departamento,
  // municipio y modalidad aplicados): suma lo que el backend envía por prestador y modalidad.
  // asignada = con Código NT (user_asignado); pendiente = total − asignada → siempre cuadra.
  // Sin filtros se usa el conteo general de la población (prop «conteos»), que incluye toda la base.
  const resumenPob = useMemo(() => {
    if (!hayFiltros && conteos) return conteos;
    let total = 0, asignada = 0;
    procesadas.forEach(p => Object.entries(p.poblacion || {}).forEach(([mod, v]) => {
      if (fModalidad && mod !== fModalidad) return;   // con «Modalidad Pago», solo esa modalidad
      total += Number(v.total || 0); asignada += Number(v.asignada || 0);
    }));
    return { total, asignada, pendiente: total - asignada };
  }, [procesadas, fModalidad, hayFiltros, conteos]);

  const totalPaginas = Math.max(1, Math.ceil(procesadas.length / POR_PAGINA));
  const pagActual = Math.min(pagina, totalPaginas);
  const visibles = procesadas.slice((pagActual - 1) * POR_PAGINA, pagActual * POR_PAGINA);

  function ordenarPor(col) {
    setOrden(o => o.col === col ? { col, dir: o.dir === 'asc' ? 'desc' : 'asc' } : { col, dir: 'asc' });
  }
  function celda(col, v) {
    if (col === 'activo') return v ? <span className="badge bg-success">Sí</span> : <span className="badge bg-secondary">No</span>;
    if (col === 'total_nt') return <span className="badge bg-info text-dark">{Number(v || 0)}</span>;
    if (col === 'codigo_habilitacion' || col === 'nit') return v ? <code>{String(v)}</code> : '—';
    return v === null || v === undefined || v === '' ? '—' : String(v);
  }
  // Columnas numéricas cortas: centradas
  const CENTRADAS = new Set(['id', 'total_nt', 'zona']);

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que dejan los filtros
    <div className="card p-3 card-tabla">
      {/* Encabezado (igual al listado de NT): título a la izquierda, Volver a la derecha */}
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-heart-pulse me-2 text-danger"></i>Nueva Nota Técnica RCV</h5>
        <span className="ms-2 text-muted" style={{ fontSize: '.78rem' }}>Seleccione el prestador para crear la NT</span>
        {onVolver && (
          <button className="btn btn-sm btn-outline-secondary ms-auto" onClick={onVolver}>
            <i className="fas fa-arrow-left me-1"></i>Volver
          </button>)}
      </div>

      {/* Barra de filtros en UNA fila (como "Notas Técnicas RCV"):
          [Buscar] [Departamento] [Municipio] [Modalidad Pago] [Limpiar] ··· resumen de población · n prestadores */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        <input type="text" className="form-control form-control-sm" style={{ width: 280 }}
               placeholder="🔍 Buscar razón social, NIT, código…"
               value={q} onChange={e => { setPagina(1); setQ(e.target.value); }} />
        {/* Departamento + Municipio (dependiente): catálogo único del sistema */}
        <FiltroGeo depto={fDepto} mun={fMun} onChange={(depto, mun) => { setFDepto(depto); setFMun(mun); setPagina(1); }} />
        {/* (Se ocultó el filtro «Zona: todas / Rural / Urbano»: no era necesario en esta vista) */}
        {/* Modalidad Pago: prestadores con población susceptible de esa modalidad (Cápita / PGP) */}
        <select className="form-select form-select-sm" style={{ width: 175 }} value={fModalidad}
                aria-label="Modalidad Pago" title="Prestadores con población de esta modalidad de pago"
                onChange={e => { setFModalidad(e.target.value); setPagina(1); }}>
          <option value="">Modalidad Pago: todas</option>
          {MODALIDADES.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        {hayFiltros && (
          <button className="btn btn-sm btn-outline-secondary" onClick={limpiar}>
            <i className="fas fa-eraser me-1"></i>Limpiar</button>)}
        {/* Resumen de la población de los prestadores mostrados (respeta los filtros) */}
        <span className="ms-auto small text-muted text-nowrap"
              title={hayFiltros ? 'Población de los prestadores filtrados' : 'Toda la población susceptible'}>
          {/* Asignada = con Código NT (user_asignado); Pendiente = sin Código NT;
              Registros = total de la población susceptible (asignada + pendiente) */}
          {(conteos || filas.length > 0) && <>
            <span title="Población con Código NT asignado (user_asignado)">Asignada: <strong className="text-dark">{num(resumenPob.asignada)}</strong></span>
            {' · '}<span title="Población sin Código NT">Pendiente: <strong className="text-dark">{num(resumenPob.pendiente)}</strong></span>
            {' · '}<span title="Total de la población susceptible">Registros: <strong className="text-dark">{num(resumenPob.total)}</strong></span>
            <span className="mx-2">|</span></>}
          {procesadas.length} prestador(es)
        </span>
      </div>

      {error && <div className="alert alert-danger py-2">
        <i className="fas fa-circle-exclamation me-2"></i>{error}</div>}

      {/* Alto FIJO (tabla-scroll, el mismo en todas las tablas del sistema): no depende del número
          de prestadores; scroll vertical interno y encabezado fijo. Ancho, scroll horizontal y
          columna de acciones sin cambios. */}
      <div className="tbl-scroll tabla-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 1100 }}>
          <thead>
            <tr>
              {columnas.map(c => (
                <th key={c} className={CENTRADAS.has(c) ? 'text-center' : ''}
                    style={{ cursor: 'pointer', whiteSpace: 'nowrap' }} onClick={() => ordenarPor(c)}
                    title="Ordenar">
                  {ETIQUETAS[c] || c}
                  {orden.col === c && <i className={`fas fa-sort-${orden.dir === 'asc' ? 'up' : 'down'} ms-1`}></i>}
                </th>
              ))}
              {/* Acciones al final, a la derecha de "N.º NT creadas" */}
              <th style={{ whiteSpace: 'nowrap' }}>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {cargando && <tr><td colSpan={columnas.length + 1} className="text-center py-3 text-muted">Cargando prestadores…</td></tr>}
            {!cargando && visibles.length === 0 && (
              <tr><td colSpan={columnas.length + 1} className="text-center py-4 text-muted">
                <i className="fas fa-hospital fa-2x d-block mb-2 opacity-25"></i>
                {hayFiltros ? 'Ningún prestador coincide con los filtros.' : 'Sin prestadores.'}</td></tr>)}
            {visibles.map(p => (
              <tr key={p.id}>
                {columnas.map(c => (
                  <td key={c} className={CENTRADAS.has(c) ? 'text-center' : ''} style={{ whiteSpace: 'nowrap' }}
                      title={c === 'razon_social' ? p[c] : undefined}>{celda(c, p[c])}</td>))}
                <td className="text-nowrap">
                  <button className="btn btn-xs btn-success me-1" title="Crear NT para este prestador"
                          onClick={() => onCrearNT(p, fModalidad)}>
                    <i className="fas fa-plus me-1"></i>Crear NT
                  </button>
                  <button className="btn btn-xs btn-outline-primary" title="Ver notas técnicas creadas"
                          onClick={() => setVerNotas(p)}>
                    <i className="fas fa-folder-open me-1"></i>Ver NT
                  </button>
                </td>
              </tr>))}
          </tbody>
        </table>
      </div>

      {/* Paginación (solo si hay más de una página) */}
      {totalPaginas > 1 && (
        <div className="d-flex gap-1 mt-2 justify-content-end align-items-center">
          <button className="btn btn-xs btn-outline-secondary" disabled={pagActual <= 1} onClick={() => setPagina(p => p - 1)}>«</button>
          <span className="small px-2">Pág. {pagActual} / {totalPaginas}</span>
          <button className="btn btn-xs btn-outline-secondary" disabled={pagActual >= totalPaginas} onClick={() => setPagina(p => p + 1)}>»</button>
        </div>)}

      {/* Modal con las NT creadas del prestador (vigentes por defecto + histórico) */}
      {verNotas && <ModalNotasPrestador prestador={verNotas} onCerrar={() => setVerNotas(null)} />}
    </div>
  );
}
