import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarIps } from '../../api/notas';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');

// Panel del prestador (IPS): NTs enviadas a su institución.
export default function RevisarNT() {
  const navigate = useNavigate();
  const [notas, setNotas] = useState([]);
  const [cargando, setCargando] = useState(true);

  useEffect(() => {
    listarIps().then(r => r.success && setNotas(r.data)).finally(() => setCargando(false));
  }, []);

  return (
    <div className="card p-3">
      <h5 className="fw-bold mb-2"><i className="fas fa-hospital me-2 text-secondary"></i>Revisar Notas Técnicas</h5>
      <div className="tbl-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 820 }}>
          <thead><tr>
            <th>Código NT</th><th>Período</th><th>Pob. Susc.</th><th>Contrato</th>
            <th>Costo Total</th><th>Estado</th>
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={6} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && notas.length === 0 && (
              <tr><td colSpan={6} className="text-center py-4 text-muted">No tiene NT enviadas por revisar.</td></tr>)}
            {notas.map(n => (
              <tr key={n.id}>
                <td><code>{n.codigo_nt}</code></td>
                <td className="text-center">{n.periodo_meses || '—'} m</td>
                <td className="text-center">{(n.pob_susceptible || 0).toLocaleString('es-CO')}</td>
                <td>{n.numero_contrato || '—'}</td>
                <td className="text-end">{fmtCOP(n.costo_total)}</td>
                <td><span className="badge bg-light text-dark border">{n.estado}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
