import { useEffect, useState } from 'react';
import {
  BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, LabelList,
} from 'recharts';
import { useAuth } from '../context/AuthContext';
import { getDashboard } from '../api/dashboard';
import Kpi from '../components/Kpi';
import { ETAPAS, ESTADOS_CICLO, etapaDe, etiquetaEstado } from '../utils/cicloNT';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const fmtNum = (n) => Number(n || 0).toLocaleString('es-CO');
// Porcentaje con un decimal (solo para mostrar; no altera los valores del backend)
const pct = (parte, total) => (total ? ((parte / total) * 100).toLocaleString('es-CO', { maximumFractionDigits: 1 }) : '0') + ' %';

// Colores de las gráficas tomados del tema (sontec.css): color principal #5F9EA0 y estados.
const C = { principal: '#5F9EA0', pendiente: '#d03b3b', rejilla: '#e7f0f1', eje: '#71717a', tinta2: '#52525b' };

// Etiqueta de cada estado: ciclo de vida compartido, con la etapa (①②③) al inicio
const etiquetaConEtapa = (e) => {
  const et = ETAPAS[etapaDe(e)];
  return et ? `${['', '①', '②', '③', '④'][et.orden]} ${etiquetaEstado(e)}` : etiquetaEstado(e);
};

// Nombre corto del mes para el eje: "2026-11" → "nov 2026"
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const fmtMes = (m) => { const [a, mm] = String(m).split('-'); return MESES[Number(mm) - 1] ? `${MESES[Number(mm) - 1]} ${a}` : m; };

// Eje de conteos ajustado al máximo real (evita que con valores 1–2 el eje llegue hasta 4)
const ejeConteo = (filas) => {
  const max = Math.max(1, ...filas.map(f => f.n || 0));
  return { domain: [0, max], tickCount: Math.min(max, 4) + 1, allowDecimals: false };
};

// Estilo común de los tooltips: tarjeta blanca con borde del tema
const tooltipProps = {
  contentStyle: { border: '1px solid #5F9EA0', borderRadius: 5, fontSize: 12, padding: '6px 10px', boxShadow: '0 4px 12px rgba(24,24,27,.06)' },
  labelStyle: { fontWeight: 600, color: '#18181b', marginBottom: 2 },
  itemStyle: { color: C.tinta2, padding: 0 },
  cursor: { fill: 'rgba(95,158,160,.08)' },
};

// Tarjeta de gráfica: encabezado con título y descripción, y aviso cuando no hay datos
function TarjetaGrafica({ titulo, descripcion, vacio, children }) {
  return (
    <div className="card graf h-100">
      <div className="graf-encab">
        <div className="min-w-0">
          <div className="graf-titulo">{titulo}</div>
          {descripcion && <div className="graf-desc">{descripcion}</div>}
        </div>
      </div>
      <div className="graf-cuerpo">
        {vacio ? <div className="graf-vacio"><i className="fas fa-chart-simple"></i>Sin datos para mostrar</div> : children}
      </div>
    </div>
  );
}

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
    { name: 'Asignada', value: pob.asignada, color: C.principal },
    { name: 'Pendiente', value: pob.pendiente, color: C.pendiente },
  ];
  // Solo presentación: nombre legible del estado y del mes
  // Estados ordenados según el ciclo de vida (no por cantidad), con su etapa
  const ordenCiclo = (e) => { const i = ESTADOS_CICLO.indexOf(e); return i < 0 ? 99 : i; };
  const porEstado = (d.por_estado || []).map(e => ({ ...e, etiqueta: etiquetaConEtapa(e.estado) }))
    .sort((a, b) => ordenCiclo(a.estado) - ordenCiclo(b.estado));
  const porMes = (d.nt_por_mes || []).map(m => ({ ...m, etiqueta: fmtMes(m.mes) }));
  // Fecha del día con solo la primera letra en mayúscula ("Sábado, 21 de noviembre de 2026")
  const hoyTxt = new Date().toLocaleDateString('es-CO', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  const hoy = hoyTxt.charAt(0).toUpperCase() + hoyTxt.slice(1);

  return (
    <div>
      {/* Encabezado: título, descripción y fecha del día */}
      <div className="pag-encab">
        <div>
          <h5 className="fw-bold mb-0">
            <i className="fas fa-gauge-high me-2 text-secondary"></i>Dashboard · {usuario?.nombre}
          </h5>
          <div className="pag-sub">Resumen general de notas técnicas y población susceptible</div>
        </div>
        <div className="pag-fecha"><i className="far fa-calendar me-1"></i>{hoy}</div>
      </div>

      {/* Tarjetas KPI: etiqueta a la izquierda y valor a la derecha (componente Kpi) */}
      <div className="row g-2 mb-3">
        <div className="col-6 col-md-3">
          <Kpi icono="fa-file-lines" etiqueta="Notas Técnicas" valor={fmtNum(d.total_nt)} ayuda="Total registradas" />
        </div>
        <div className="col-6 col-md-3">
          <Kpi icono="fa-handshake" etiqueta="Concertadas+" valor={fmtNum(d.nt_concertadas)} claseValor="text-success"
               ayuda={`${pct(d.nt_concertadas, d.total_nt)} del total`} />
        </div>
        <div className="col-6 col-md-3">
          <Kpi icono="fa-sack-dollar" etiqueta="Costo total NT" valor={fmtCOP(d.costo_total)}
               claseValor="metric-val-sm" ayuda="Servicios + medicamentos" />
        </div>
        <div className="col-6 col-md-3">
          <Kpi icono="fa-users" etiqueta="Pob. pendiente" valor={fmtNum(pob.pendiente)} claseValor="text-danger"
               ayuda={`de ${fmtNum(pob.total)} registros`} />
        </div>
      </div>

      <div className="row g-2">
        {/* NT por estado: barras horizontales para que los nombres de estado se lean completos */}
        <div className="col-md-7">
          <TarjetaGrafica titulo="NT por estado" descripcion="Cantidad de notas técnicas en cada estado" vacio={!porEstado.length}>
            <ResponsiveContainer width="100%" height={Math.max(180, porEstado.length * 34 + 30)}>
              <BarChart data={porEstado} layout="vertical" margin={{ top: 4, right: 32, left: 4, bottom: 4 }}>
                <CartesianGrid horizontal={false} stroke={C.rejilla} />
                <XAxis type="number" {...ejeConteo(porEstado)} tick={{ fontSize: 11, fill: C.eje }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="etiqueta" width={130} tick={{ fontSize: 12, fill: C.tinta2 }} axisLine={false} tickLine={false} />
                <Tooltip {...tooltipProps} formatter={(v) => [fmtNum(v), 'Notas técnicas']} />
                <Bar dataKey="n" fill={C.principal} radius={[0, 4, 4, 0]} barSize={18}>
                  <LabelList dataKey="n" position="right" style={{ fontSize: 11, fill: '#18181b', fontWeight: 600 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </TarjetaGrafica>
        </div>

        {/* Población asignada vs pendiente: dona con el total en el centro y leyenda con cifras */}
        <div className="col-md-5">
          <TarjetaGrafica titulo="Población susceptible" descripcion="Asignada a una NT frente a pendiente por asignar" vacio={!pob.total}>
            <div className="graf-dona">
              <div className="graf-dona-graf">
                <ResponsiveContainer width="100%" height={190}>
                  <PieChart>
                    {/* Separación entre porciones solo si hay dos porciones con valor */}
                    <Pie data={dataPob} dataKey="value" nameKey="name" innerRadius={58} outerRadius={82}
                         paddingAngle={pob.asignada && pob.pendiente ? 2 : 0} stroke="none" startAngle={90} endAngle={-270}>
                      {dataPob.map(p => <Cell key={p.name} fill={p.color} />)}
                    </Pie>
                    <Tooltip {...tooltipProps} formatter={(v, n) => [`${fmtNum(v)} (${pct(v, pob.total)})`, n]} />
                  </PieChart>
                </ResponsiveContainer>
                <div className="graf-dona-centro">
                  <div className="graf-dona-num">{fmtNum(pob.total)}</div>
                  <div className="graf-dona-lbl">registros</div>
                </div>
              </div>
              <ul className="graf-leyenda">
                {dataPob.map(p => (
                  <li key={p.name}>
                    <span className="graf-punto" style={{ background: p.color }}></span>
                    <span className="graf-leyenda-nom">{p.name}</span>
                    <span className="graf-leyenda-val">{fmtNum(p.value)}</span>
                    <span className="graf-leyenda-pct">{pct(p.value, pob.total)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </TarjetaGrafica>
        </div>

        {/* NT por mes: columnas con el color principal (se leen bien aunque haya pocos meses) */}
        <div className="col-12">
          <TarjetaGrafica titulo="NT creadas por mes" descripcion="Últimos 6 meses" vacio={!porMes.length}>
            <ResponsiveContainer width="100%" height={210}>
              <BarChart data={porMes} margin={{ top: 18, right: 16, left: -12, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={C.rejilla} />
                <XAxis dataKey="etiqueta" tick={{ fontSize: 11, fill: C.eje }} axisLine={{ stroke: C.rejilla }} tickLine={false} />
                <YAxis {...ejeConteo(porMes)} tick={{ fontSize: 11, fill: C.eje }} axisLine={false} tickLine={false} />
                <Tooltip {...tooltipProps} formatter={(v) => [fmtNum(v), 'NT creadas']} />
                <Bar dataKey="n" fill={C.principal} radius={[4, 4, 0, 0]} maxBarSize={44}>
                  <LabelList dataKey="n" position="top" style={{ fontSize: 11, fill: '#18181b', fontWeight: 600 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </TarjetaGrafica>
        </div>
      </div>
    </div>
  );
}
