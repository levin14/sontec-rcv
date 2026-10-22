import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarConcertacion, concertar, guardarContrato, enviarIps } from '../../api/notas';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');

// Panel de Concertación (EPS): acciones según el estado de cada NT.
export default function ListaConcertacion() {
  const navigate = useNavigate();
  const [notas, setNotas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');

  const cargar = useCallback(() => {
    setCargando(true);
    listarConcertacion().then(r => r.success && setNotas(r.data)).finally(() => setCargando(false));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  async function accion(fn, id, okMsg) {
    setMsg('');
    try { const r = await fn(id); if (r.success) { alert('✅ ' + (okMsg || r.message)); cargar(); } else setMsg(r.message); }
    catch (e) { setMsg(e.response?.data?.message || e.message); }
  }

  async function onContrato(id) {
    const numero = prompt('Número de contrato:');
    if (!numero) return;
    try {
      const r = await guardarContrato(id, numero);
      if (r.success) { alert(`✅ Contrato guardado. Población asignada: ${r.data.poblacion_marcada} registros.`); cargar(); }
      else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
  }

  return (
    <div className="card p-3">
      <h5 className="fw-bold mb-2"><i className="fas fa-handshake me-2 text-secondary"></i>Concertación</h5>
      {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}
      <div className="tbl-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 1020 }}>
          <thead><tr>
            <th>Código NT</th><th>Prestador</th><th>Pob. Susc.</th><th>Contrato</th>
            <th>Costo Total</th><th>Estado</th><th>Acciones</th>
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={7} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && notas.length === 0 && (
              <tr><td colSpan={7} className="text-center py-4 text-muted">Sin NT en concertación.</td></tr>)}
            {notas.map(n => (
              <tr key={n.id}>
                <td><code>{n.codigo_nt}</code></td>
                <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={n.prestador}>{n.prestador}</td>
                <td className="text-center">{(n.pob_susceptible || 0).toLocaleString('es-CO')}</td>
                <td>{n.numero_contrato || <span className="text-muted">—</span>}</td>
                <td className="text-end">{fmtCOP(n.costo_total)}</td>
                <td><span className="badge bg-light text-dark border">{n.estado}</span></td>
                <td>
                  <div className="d-flex gap-1 flex-wrap">
                    <button className="btn btn-xs btn-outline-secondary" onClick={() => navigate(`/notas/${n.id}`)} title="Ver">
                      <i className="fas fa-eye"></i></button>
                    {n.estado === 'REVISION_PSS' && (
                      <button className="btn btn-xs btn-success" onClick={() => accion(concertar, n.id, 'NT concertada.')}>
                        <i className="fas fa-check me-1"></i>Concertar</button>)}
                    {n.estado === 'CONCERTADA' && (
                      <>
                        <button className="btn btn-xs btn-outline-primary" onClick={() => onContrato(n.id)}>
                          <i className="fas fa-file-contract me-1"></i>Contrato</button>
                        <button className="btn btn-xs btn-warning" onClick={() => accion(enviarIps, n.id, 'NT enviada a la IPS.')}>
                          <i className="fas fa-paper-plane me-1"></i>Enviar IPS</button>
                      </>)}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
