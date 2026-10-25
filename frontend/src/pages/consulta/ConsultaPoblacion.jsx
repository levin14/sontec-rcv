import { useState, useEffect, useCallback } from 'react';
import { getDepartamentos, getMunicipios, getPrestadores, consultarPoblacion } from '../../api/notas';

const ESTADOS = [
  { v: 'todos', t: 'Todos' },
  { v: 'pendiente', t: 'Pendiente por asignar' },
  { v: 'asignada', t: 'Asignada' },
  { v: 'concertada', t: 'Concertada' },
];

// Módulo Consulta Población: búsqueda de población susceptible con filtros,
// estado de asignación y paginación. Muestra el codigoSiris y la NT asignada.
export default function ConsultaPoblacion() {
  const [deptos, setDeptos] = useState([]);
  const [muns, setMuns] = useState([]);
  const [prestadores, setPrestadores] = useState([]);
  const [f, setF] = useState({ depto: '', mun: '', cod: '', regimen: '', identificacion: '', estado: 'todos' });
  const [pagina, setPagina] = useState(1);
  const [data, setData] = useState({ data: [], total: 0, pagina: 1, paginas: 1 });
  const [cargando, setCargando] = useState(false);

  useEffect(() => { getDepartamentos().then(r => r.success && setDeptos(r.data)); }, []);
  useEffect(() => { if (f.depto) getMunicipios(f.depto).then(r => r.success && setMuns(r.data)); else setMuns([]); }, [f.depto]);
  useEffect(() => { getPrestadores(f.depto, f.mun).then(r => r.success && setPrestadores(r.data)); }, [f.depto, f.mun]);

  const consultar = useCallback(() => {
    setCargando(true);
    const params = { estado: f.estado, pagina, por_pagina: 25 };
    ['depto', 'mun', 'cod', 'regimen', 'identificacion'].forEach(k => { if (f[k]) params[k] = f[k]; });
    consultarPoblacion(params).then(r => r.success && setData(r.data)).finally(() => setCargando(false));
  }, [f, pagina]);
  useEffect(() => { consultar(); }, [pagina]);     // al cambiar de página
  useEffect(() => { setPagina(1); }, [f.estado]);  // reset de página al cambiar estado

  function badgeEstado(ua) {
    return ua
      ? <span className="badge bg-danger" title={`NT: ${ua}`}>Asignada</span>
      : <span className="badge bg-success">Pendiente</span>;
  }

  return (
    <div className="card p-3">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-users me-2 text-secondary"></i>Consulta Población</h5>
        <span className="ms-auto small text-muted">{data.total.toLocaleString('es-CO')} registros</span>
      </div>

      {/* Filtros */}
      {/* Todos los filtros en una sola fila (columnas flexibles) */}
      <div className="row g-2 mb-2 align-items-end">
        <div className="col"><select className="form-select form-select-sm" value={f.depto}
              onChange={e => setF({ ...f, depto: e.target.value, mun: '', cod: '' })}>
          <option value="">Departamento</option>
          {deptos.map(d => <option key={d} value={d}>{d}</option>)}
        </select></div>
        <div className="col"><select className="form-select form-select-sm" value={f.mun}
              onChange={e => setF({ ...f, mun: e.target.value, cod: '' })}>
          <option value="">Municipio</option>
          {muns.map(m => <option key={m} value={m}>{m}</option>)}
        </select></div>
        <div className="col"><select className="form-select form-select-sm" value={f.cod}
              onChange={e => setF({ ...f, cod: e.target.value })}>
          <option value="">Prestador</option>
          {/* Cada opción: código de habilitación + nombre de la IPS primaria (razon_social) */}
          {prestadores.map(p => <option key={p.cod_habilitacion} value={p.cod_habilitacion}>{p.cod_habilitacion} - {p.razon_social}</option>)}
        </select></div>
        <div className="col"><select className="form-select form-select-sm" value={f.estado}
              onChange={e => setF({ ...f, estado: e.target.value })}>
          {ESTADOS.map(e => <option key={e.v} value={e.v}>{e.t}</option>)}
        </select></div>
        <div className="col"><select className="form-select form-select-sm" value={f.regimen}
              onChange={e => setF({ ...f, regimen: e.target.value })}>
          <option value="">Régimen</option>
          <option>Subsidiado</option><option>Contributivo</option>
        </select></div>
        <div className="col"><input className="form-control form-control-sm" placeholder="🔍 Identificación"
              value={f.identificacion} onChange={e => setF({ ...f, identificacion: e.target.value })} /></div>
        <div className="col-auto"><button className="btn btn-sm btn-primary" onClick={() => { setPagina(1); consultar(); }}>
          <i className="fas fa-filter"></i></button></div>
      </div>

      <div className="tbl-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 1320 }}>
          <thead><tr>
            <th>Tipo</th><th>Identificación</th><th>Nombre</th><th>Sexo</th>
            <th>Teléfono</th><th>Depto.</th><th>Municipio</th><th>Régimen</th><th>Patología</th><th>Estadio</th>
            <th>Creatinina</th><th>Fec. Creatinina</th><th>TFG</th>
            <th>User Asignado</th><th>N.º Contrato</th><th>Estado</th>
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={16} className="text-center py-3 text-muted">Consultando…</td></tr>}
            {!cargando && data.data.length === 0 && (
              <tr><td colSpan={16} className="text-center py-4 text-muted">Sin resultados</td></tr>)}
            {data.data.map(r => (
              <tr key={r.id}>
                <td>{r.tipo_id || '—'}</td>
                <td><code>{r.identificacion}</code></td>
                <td title={r.nombre_completo} style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.nombre_completo || '—'}</td>
                <td className="text-center">{r.genero || '—'}</td>
                <td>{r.telefono || '—'}</td>
                <td>{r.departamento || '—'}</td><td>{r.municipio || '—'}</td>
                <td>{r.regimen || '—'}</td><td>{r.patologia || '—'}</td>
                <td className="text-center">{r.estadio_erc || '—'}</td>
                <td className="text-center">{r.creatinina ?? '—'}</td>
                <td>{r.fecha_creatinina ? String(r.fecha_creatinina).slice(0, 10) : '—'}</td>
                <td className="text-center">{r.tfg ?? '—'}</td>
                {/* user_asignado: código de la NT asignada; si está vacío → pendiente */}
                <td>{r.user_asignado
                  ? <span className="badge bg-danger" title="Asignado a esta NT">{r.user_asignado}</span>
                  : <span className="text-muted">— Pendiente —</span>}</td>
                {/* N.º de contrato asociado a la NT asignada (si aplica) */}
                <td>{r.numero_contrato
                  ? <span className="badge bg-success-subtle text-success border border-success-subtle">{r.numero_contrato}</span>
                  : <span className="text-muted">—</span>}</td>
                <td>{badgeEstado(r.user_asignado)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="d-flex gap-1 mt-2 justify-content-end">
        <button className="btn btn-xs btn-outline-secondary" disabled={pagina <= 1} onClick={() => setPagina(p => p - 1)}>«</button>
        <span className="small align-self-center px-2">Pág. {data.pagina} / {data.paginas}</span>
        <button className="btn btn-xs btn-outline-secondary" disabled={pagina >= data.paginas} onClick={() => setPagina(p => p + 1)}>»</button>
      </div>
    </div>
  );
}
