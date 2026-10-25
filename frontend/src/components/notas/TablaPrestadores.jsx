import { useState, useEffect, useMemo } from 'react';
import { prestadoresConNT } from '../../api/notas';
import ModalNotasPrestador from './ModalNotasPrestador';

/**
 * Tabla de prestadores (public.prestadores) con TODAS sus columnas + el número
 * de NT-RCV creadas por prestador. Permite buscar, ordenar y paginar, y crear
 * una NT directamente desde la fila (toma depto/municipio/prestador de esa fila).
 *
 * Props:
 *   onCrearNT(prestador) → inicia la creación de la NT con ese prestador.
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
]);

export default function TablaPrestadores({ onCrearNT }) {
  const [filas, setFilas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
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

  // Búsqueda (en todas las columnas) + ordenamiento
  const procesadas = useMemo(() => {
    const txt = q.trim().toLowerCase();
    let r = !txt ? filas : filas.filter(p =>
      Object.values(p).some(v => String(v ?? '').toLowerCase().includes(txt)));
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
  }, [filas, q, orden]);

  const totalPaginas = Math.max(1, Math.ceil(procesadas.length / POR_PAGINA));
  const pagActual = Math.min(pagina, totalPaginas);
  const visibles = procesadas.slice((pagActual - 1) * POR_PAGINA, pagActual * POR_PAGINA);

  function ordenarPor(col) {
    setOrden(o => o.col === col ? { col, dir: o.dir === 'asc' ? 'desc' : 'asc' } : { col, dir: 'asc' });
  }
  function celda(col, v) {
    if (col === 'activo') return v ? <span className="badge bg-success">Sí</span> : <span className="badge bg-secondary">No</span>;
    if (col === 'total_nt') return <span className="badge bg-info text-dark">{Number(v || 0)}</span>;
    return v === null || v === undefined || v === '' ? '—' : String(v);
  }

  return (
    <div className="nt-section">
      <div className="nt-sh"><i className="fas fa-hospital-user"></i>Seleccione el prestador para crear la NT</div>
      <div className="nt-sb">
        <div className="d-flex gap-2 py-1 flex-wrap align-items-center">
          <input className="form-control form-control-sm" style={{ maxWidth: 320 }}
                 placeholder="🔍 Buscar por razón social, NIT, código, municipio…"
                 value={q} onChange={e => { setPagina(1); setQ(e.target.value); }} />
          <span className="ms-auto small text-muted">{procesadas.length} prestador(es)</span>
        </div>

        {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
          <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

        <div className="tbl-scroll">
          <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 1200 }}>
            <thead>
              <tr>
                {columnas.map(c => (
                  <th key={c} style={{ cursor: 'pointer', whiteSpace: 'nowrap' }} onClick={() => ordenarPor(c)}>
                    {ETIQUETAS[c] || c}
                    {orden.col === c && <i className={`fas fa-sort-${orden.dir === 'asc' ? 'up' : 'down'} ms-1`}></i>}
                  </th>
                ))}
                {/* Acción al final, a la derecha de "N.º NT creadas" */}
                <th style={{ minWidth: 150, whiteSpace: 'nowrap' }}>Acción</th>
              </tr>
            </thead>
            <tbody>
              {cargando && <tr><td colSpan={columnas.length + 1} className="text-center py-3 text-muted">Cargando prestadores…</td></tr>}
              {!cargando && visibles.length === 0 && (
                <tr><td colSpan={columnas.length + 1} className="text-center py-4 text-muted">Sin prestadores.</td></tr>)}
              {visibles.map(p => (
                <tr key={p.id}>
                  {columnas.map(c => <td key={c} style={{ whiteSpace: 'nowrap' }}>{celda(c, p[c])}</td>)}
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

        {/* Paginación */}
        <div className="d-flex gap-1 mt-2 justify-content-end align-items-center">
          <button className="btn btn-xs btn-outline-secondary" disabled={pagActual <= 1} onClick={() => setPagina(p => p - 1)}>«</button>
          <span className="small px-2">Pág. {pagActual} / {totalPaginas}</span>
          <button className="btn btn-xs btn-outline-secondary" disabled={pagActual >= totalPaginas} onClick={() => setPagina(p => p + 1)}>»</button>
        </div>
      </div>

      {/* Modal con las NT creadas del prestador (vigentes por defecto + histórico) */}
      {verNotas && <ModalNotasPrestador prestador={verNotas} onCerrar={() => setVerNotas(null)} />}
    </div>
  );
}
