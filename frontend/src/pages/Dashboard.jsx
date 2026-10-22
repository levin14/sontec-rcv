import { useEffect, useState } from 'react';
import {
  BarChart, Bar, PieChart, Pie, Cell, LineChart, Line,
  XAxis, YAxis, Tooltip, ResponsiveContainer, Legend, CartesianGrid,
} from 'recharts';
import { useAuth } from '../context/AuthContext';
import { getDashboard } from '../api/dashboard';

const COLORS = ['#3d4a5c', '#b04a52', '#4a7a5a', '#b08a4a', '#4a6a8a', '#7a6a8a'];
const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');

// Dashboard con indicadores y gráficas (Fase 5).
export default function Dashboard() {
  const { usuario } = useAuth();
  const [d, setD] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    getDashboard()
      .then(r => r.success ? setD(r.data) : setError(r.message))
      .catch(e => setError(e.response?.data?.message || e.message));
  }, []);

  if (error) return <div className="alert alert-warning">{error}</div>;
  if (!d) return <div className="p-4 text-muted">Cargando indicadores…</div>;

  const pob = d.poblacion || { asignada: 0, pendiente: 0, total: 0 };
  const dataPob = [
    { name: 'Pendiente', value: pob.pendiente },
    { name: 'Asignada', value: pob.asignada },
  ];

  return (
    <div>
      <h5 className="fw-bold mb-3">
        <i className="fas fa-gauge-high me-2 text-secondary"></i>Dashboard · {usuario?.nombre}
      </h5>

      {/* Tarjetas KPI */}
      <div className="row g-2 mb-3">
        <div className="col-6 col-md-3"><div className="card p-3"><div className="metric-val">{d.total_nt}</div><div className="metric-lbl">Notas Técnicas</div></div></div>
        <div className="col-6 col-md-3"><div className="card p-3"><div className="metric-val text-success">{d.nt_concertadas}</div><div className="metric-lbl">Concertadas+</div></div></div>
        <div className="col-6 col-md-3"><div className="card p-3"><div className="metric-val" style={{ fontSize: '1.05rem' }}>{fmtCOP(d.costo_total)}</div><div className="metric-lbl">Costo total NT</div></div></div>
        <div className="col-6 col-md-3"><div className="card p-3"><div className="metric-val text-danger">{pob.pendiente.toLocaleString('es-CO')}</div><div className="metric-lbl">Pob. pendiente</div></div></div>
      </div>

      <div className="row g-2">
        {/* NT por estado */}
        <div className="col-md-6">
          <div className="card p-3">
            <strong className="d-block mb-2" style={{ fontSize: '.82rem' }}>NT por estado</strong>
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={d.por_estado}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
                <XAxis dataKey="estado" tick={{ fontSize: 10 }} interval={0} angle={-15} textAnchor="end" height={50} />
                <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="n" fill="#3d4a5c" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Población asignada vs pendiente */}
        <div className="col-md-6">
          <div className="card p-3">
            <strong className="d-block mb-2" style={{ fontSize: '.82rem' }}>Población susceptible</strong>
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={dataPob} dataKey="value" nameKey="name" outerRadius={80} label>
                  <Cell fill="#4a7a5a" /><Cell fill="#b04a52" />
                </Pie>
                <Tooltip /><Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Top prestadores */}
        <div className="col-md-7">
          <div className="card p-3">
            <strong className="d-block mb-2" style={{ fontSize: '.82rem' }}>Top prestadores (por NT)</strong>
            <table className="table s-tbl mb-0">
              <thead><tr><th>Prestador</th><th className="text-center">NT</th><th className="text-end">Costo</th></tr></thead>
              <tbody>
                {d.top_prestadores.length === 0 && <tr><td colSpan={3} className="text-center text-muted py-3">Sin datos</td></tr>}
                {d.top_prestadores.map((p, i) => (
                  <tr key={i}>
                    <td style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.prestador}</td>
                    <td className="text-center">{p.nts}</td>
                    <td className="text-end">{fmtCOP(p.costo)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* NT por mes */}
        <div className="col-md-5">
          <div className="card p-3">
            <strong className="d-block mb-2" style={{ fontSize: '.82rem' }}>NT creadas por mes</strong>
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={d.nt_por_mes}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eee" />
                <XAxis dataKey="mes" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                <Tooltip />
                <Line type="monotone" dataKey="n" stroke="#b04a52" strokeWidth={2} dot />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
