import { useState, useEffect, useMemo } from 'react';
import { prestadoresConNT } from '../../api/notas';
import ModalNotasPrestador from './ModalNotasPrestador';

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
 *   onCrearNT(prestador) → inicia la creación de la NT con ese prestador.
 *   conteos              → { pendiente, asignada, total } de la población (opcional).
 *   onVolver()           → vuelve al listado de NT.
 */

// Etiquetas legibles para los encabezados (si la columna no está, se usa su nombre)
const ETIQUETAS = {
  id: 'ID', codigo_habilitacion: 'Cód. Habilitación', nit: 'NIT', razon_social: 'Razón Social',
  nivel_atencion: 'Nivel', tipo: 'Tipo', departamento: 'Departamento', municipio: 'Municipio',
  direccion: 'Dirección', telefono: 'Teléfono', email: 'Email',
  representante_legal: 'Representante Legal', zona: 'Zona', id_usuario: 'ID Usuario',
  activo: 'Activo', total_nt: 'N.º NT creadas',
};
const POR_PAGINA = 10;

// Columnas que NO se muestran en esta vista (siguen existiendo en la BD;
// solo se ocultan aquí). La búsqueda, orden, paginación y "Crear NT" no cambian.
const COLUMNAS_OCULTAS = new Set([
  'nivel_atencion', 'tipo', 'direccion', 'telefono', 'email',
  'representante_legal', 'created_at', 'activo', 'id_usuario',
  'id', 'zona',   // ID y Zona: ya no se muestran como columnas (el filtro «Zona» de la barra se conserva)
]);

const num = (n) => Number(n || 0).toLocaleString('es-CO');
const normal = (s) => String(s ?? '').trim().toUpperCase();   // compara sin mayúsculas/espacios

export default function TablaPrestadores({ onCrearNT, conteos, onVolver }) {
  const [filas, setFilas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  // Filtros de la barra (como en el listado de NT): departamento, municipio y zona
  const [fDepto, setFDepto] = useState('');
  const [fMun, setFMun] = useState('');
  const [fZona, setFZona] = useState('');
  const [orden, setOrden] = useState({ col: 'razon_social', dir: 'asc' });
  const [pagina, setPagina] = useState(1);
  const [verNotas, setVerNotas] = useState(null);   // prestador cuyas NT se consultan

  useEffect(() => {
    setCargando(true); setError('');
    prestadoresConNT()
      .then(r => { if (r.success) setFilas(r.data || []); else setError(r.message); })
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, []);

  // Columnas dinámicas: todas las que vengan del backend (prestadores.* + total_nt),
  // excepto las que se ocultan en esta vista (COLUMNAS_OCULTAS).
  const columnas = useMemo(
    () => (filas[0] ? Object.keys(filas[0]).filter(c => !COLUMNAS_OCULTAS.has(c)) : []),
    [filas]);

  // Opciones de los filtros, tomadas de los mismos prestadores (sin repetir)
  const unicos = (lista) => [...new Set(lista.filter(Boolean).map(v => String(v).trim()))]
    .sort((a, b) => a.localeCompare(b, 'es'));
  const deptos = useMemo(() => unicos(filas.map(p => p.departamento)), [filas]);
  const muns = useMemo(() => unicos(filas.filter(p => !fDepto || normal(p.departamento) === normal(fDepto))
    .map(p => p.municipio)), [filas, fDepto]);
  const zonas = useMemo(() => unicos(filas.map(p => p.zona)), [filas]);
  const hayFiltros = q || fDepto || fMun || fZona;
  function limpiar() { setQ(''); setFDepto(''); setFMun(''); setFZona(''); setPagina(1); }

  // Filtros + búsqueda (en todas las columnas) + ordenamiento
  const procesadas = useMemo(() => {
    const txt = q.trim().toLowerCase();
    let r = filas.filter(p =>
      (!fDepto || normal(p.departamento) === normal(fDepto)) &&
      (!fMun || normal(p.municipio) === normal(fMun)) &&
      (!fZona || normal(p.zona) === normal(fZona)));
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
  }, [filas, q, orden, fDepto, fMun, fZona]);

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
          [Buscar] [Departamento] [Municipio] [Zona] [Limpiar] ··· resumen de población · n prestadores */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        <input type="text" className="form-control form-control-sm" style={{ width: 280 }}
               placeholder="🔍 Buscar razón social, NIT, código…"
               value={q} onChange={e => { setPagina(1); setQ(e.target.value); }} />
        <select className="form-select form-select-sm" style={{ width: 205 }} value={fDepto}
                onChange={e => { setFDepto(e.target.value); setFMun(''); setPagina(1); }}>
          <option value="">Todos los departamentos</option>
          {deptos.map(d => <option key={d} value={d}>{d}</option>)}
        </select>
        <select className="form-select form-select-sm" style={{ width: 190 }} value={fMun}
                onChange={e => { setFMun(e.target.value); setPagina(1); }}>
          <option value="">Todos los municipios</option>
          {muns.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        <select className="form-select form-select-sm" style={{ width: 130 }} value={fZona}
                onChange={e => { setFZona(e.target.value); setPagina(1); }}>
          <option value="">Zona: todas</option>
          {zonas.map(z => <option key={z} value={z}>{z}</option>)}
        </select>
        {hayFiltros && (
          <button className="btn btn-sm btn-outline-secondary" onClick={limpiar}>
            <i className="fas fa-eraser me-1"></i>Limpiar</button>)}
        {/* Resumen de la población (antes eran 3 cajas sueltas sobre la tarjeta) */}
        <span className="ms-auto small text-muted text-nowrap">
          {conteos && <>Población: <strong className="text-dark">{num(conteos.pendiente)}</strong> pendiente
            {' · '}<strong className="text-dark">{num(conteos.asignada)}</strong> asignada
            {' · '}<strong className="text-dark">{num(conteos.total)}</strong> registros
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
                          onClick={() => onCrearNT(p)}>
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
