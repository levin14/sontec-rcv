import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarNotas } from '../../api/notas';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
// Etiquetas visibles de estado (el valor real que viaja al backend no cambia)
const ESTADO_LABEL = {
  EN_CREACION: 'CREACION', REVISION_PSS: 'REVISION', CONCERTADA: 'CONCERTADA',
  ENVIADO_IPS: 'ENVIADA', EN_EVALUACION: 'EN_EVALUACION', LIQUIDADA: 'LIQUIDADA', ANULADA: 'ANULADA',
};
const ESTADOS = Object.keys(ESTADO_LABEL);

const badgeRegimen = (r) => {
  const s = (r || '').toUpperCase();
  if (s.startsWith('S')) return <span className="badge bg-info text-dark">S</span>;
  if (s.startsWith('C')) return <span className="badge bg-warning text-dark">C</span>;
  return <span className="badge bg-secondary">—</span>;
};

// Página de listado de NT-RCV con filtros y acciones.
export default function ListaNotas() {
  const navigate = useNavigate();
  const [notas, setNotas] = useState([]);
  const [f, setF] = useState({ codigo: '', estado: '', depto: '', mun: '' });
  const [cargando, setCargando] = useState(false);
  const [opciones, setOpciones] = useState({ codigos: [], deptos: [], muns: [] });

  const cargar = useCallback(() => {
    setCargando(true);
    const params = { ...f }; Object.keys(params).forEach(k => params[k] === '' && delete params[k]);
    listarNotas(params).then(r => r.success && setNotas(r.data)).finally(() => setCargando(false));
  }, [f]);
  useEffect(() => { cargar(); }, []); // carga inicial
  // Opciones de los filtros tipo <select>, tomadas de la lista completa (sin filtrar)
  useEffect(() => {
    listarNotas({}).then(r => {
      if (!r.success) return;
      const uniq = (arr) => [...new Set(arr.filter(Boolean))].sort();
      setOpciones({
        codigos: uniq(r.data.map(n => n.codigo_nt)),
        deptos: uniq(r.data.map(n => n.departamento)),
        muns: uniq(r.data.map(n => n.municipio)),
      });
    });
  }, []);

  return (
    <div className="card p-3">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-heart-pulse me-2 text-danger"></i>Notas Técnicas RCV</h5>
        <button className="btn btn-sm btn-success ms-auto" onClick={() => navigate('/notas/nueva')}>
          <i className="fas fa-plus me-1"></i>Nueva NT
        </button>
      </div>

      {/* Filtros */}
      <div className="row g-2 mb-2">
        <div className="col-md-3">
          {/* Búsqueda por código de NT: input de texto (no un <select>), permite
              buscar por coincidencia parcial del código. Enter dispara la búsqueda. */}
          <input type="text" className="form-control form-control-sm" value={f.codigo}
                 placeholder="🔍 Buscar código de NT…"
                 onChange={e => setF({ ...f, codigo: e.target.value })}
                 onKeyDown={e => e.key === 'Enter' && cargar()} />
        </div>
        <div className="col-md-3">
          <select className="form-select form-select-sm" value={f.depto} onChange={e => setF({ ...f, depto: e.target.value })}>
            <option value="">Todos los departamentos</option>
            {opciones.deptos.map(d => <option key={d} value={d}>{d}</option>)}
          </select>
        </div>
        <div className="col-md-3">
          <select className="form-select form-select-sm" value={f.mun} onChange={e => setF({ ...f, mun: e.target.value })}>
            <option value="">Todos los municipios</option>
            {opciones.muns.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>
        <div className="col-md-2">
          <select className="form-select form-select-sm" value={f.estado} onChange={e => setF({ ...f, estado: e.target.value })}>
            <option value="">Todos los estados</option>
            {ESTADOS.map(e => <option key={e} value={e}>{ESTADO_LABEL[e]}</option>)}
          </select>
        </div>
        <div className="col-md-1"><button className="btn btn-sm btn-primary w-100" onClick={cargar}>
          <i className="fas fa-filter"></i></button></div>
      </div>

      <div className="tbl-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 980 }}>
          <thead><tr>
            <th>Código NT</th><th>Prestador</th><th>Creada</th><th>Período</th>
            <th>Pob. Susc.</th><th>Rég.</th><th>Modalidad</th><th>Costo Total</th><th>Estado</th><th></th>
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={10} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && notas.length === 0 && (
              <tr><td colSpan={10} className="text-center py-4 text-muted">
                <i className="fas fa-folder-open fa-2x d-block mb-2 opacity-25"></i>Sin notas técnicas.</td></tr>
            )}
            {notas.map(n => (
              <tr key={n.id}>
                <td><code>{n.codigo_nt}</code></td>
                <td title={n.prestador} style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{n.prestador}</td>
                <td>{n.created_at ? String(n.created_at).substring(0, 10) : '—'}</td>
                <td className="text-center">{n.periodo_meses || '—'} m</td>
                <td className="text-center">{(n.pob_susceptible || 0).toLocaleString('es-CO')}</td>
                <td className="text-center">{badgeRegimen(n.regimen)}</td>
                <td>{n.modalidad_pago || '—'}</td>
                <td className="text-end">{fmtCOP(n.costo_total)}</td>
                <td><span className="badge bg-light text-dark border">{ESTADO_LABEL[n.estado] || n.estado}</span></td>
                <td className="text-center">
                  <button className="btn btn-xs btn-outline-primary" title="Ver / Editar"
                          onClick={() => navigate(`/notas/${n.id}`)}>
                    <i className="fas fa-pen"></i>
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
