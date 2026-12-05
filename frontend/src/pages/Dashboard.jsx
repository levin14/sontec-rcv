import { useEffect, useState } from 'react';
import {
  BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, LabelList,
} from 'recharts';
import { useAuth } from '../context/AuthContext';
import { getDashboard } from '../api/dashboard';
import Kpi from '../components/Kpi';
import AvisoSinPendiente, { sinPendiente } from '../components/AvisoSinPendiente';
import { ETAPAS, ESTADOS_CICLO, etapaDe, etiquetaEstado } from '../utils/cicloNT';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const fmtNum = (n) => Number(n || 0).toLocaleString('es-CO');
// Porcentaje con un decimal (solo para mostrar; no altera los valores del backend)
const pct = (parte, total) => (total ? ((parte / total) * 100).toLocaleString('es-CO', { maximumFractionDigits: 1 }) : '0') + ' %';

// Colores de las gráficas tomados del tema (sontec.css): color principal #5F9EA0 y estados
// (--alerta para la población en una NT aún sin contrato, --critico para la que no está en ninguna NT).
const C = { principal: '#5F9EA0', en_nt: '#fab219', pendiente: '#d03b3b', subsidiado: '#5F9EA0',
            contributivo: '#3d6f71', rejilla: '#e7f0f1', eje: '#71717a', tinta2: '#52525b' };

// Etiqueta de cada estado: ciclo de vida compartido, con la etapa (①②③) al inicio
const etiquetaConEtapa = (e) => {
  const et = ETAPAS[etapaDe(e)];
  return et ? `${['', '①', '②', '③', '④'][et.orden]} ${etiquetaEstado(e)}` : etiquetaEstado(e);
};

// Nombre corto del mes para el eje: "2026-11" → "nov 2026"
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const fmtMes = (m) => { const [a, mm] = String(m).split('-'); return MESES[Number(mm) - 1] ? `${MESES[Number(mm) - 1]} ${a}` : m; };

// Eje de conteos con marcas ENTERAS y redondas (0, 2, 4, 6, 8…). Antes se pedían 5 marcas sobre
// [0, máximo]: con un máximo de 7 salían marcas como 1,75 que recharts redondeaba y repetía.
const ejeConteo = (filas) => {
  const max = Math.max(1, ...filas.map(f => f.n || 0));
  // Paso «redondo» (1, 2, 2,5 o 5 × 10ⁿ, entero) para que haya como máximo 5 tramos
  const mag = Math.pow(10, Math.floor(Math.log10(Math.max(1, max / 5))));
  const paso = [1, 2, 2.5, 5, 10].map(f => f * mag).find(p => Number.isInteger(p) && max / p <= 5) || 10 * mag;
  const tope = Math.ceil(max / paso) * paso;
  const ticks = Array.from({ length: tope / paso + 1 }, (_, i) => i * paso);
  return { domain: [0, tope], ticks, allowDecimals: false };
};

// Régimen de la población: S / C con su nombre completo (como en las tablas de SONTEC)
const REGIMEN = {
  subsidiado: { corto: 'S', nombre: 'Subsidiado', color: C.subsidiado },
  contributivo: { corto: 'C', nombre: 'Contributivo', color: C.contributivo },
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

  // Carga los indicadores; también al volver a la pestaña/ventana (otros usuarios pueden haber
  // guardado NT, asignado contratos o cargado población mientras el Dashboard estaba abierto).
  useEffect(() => {
    const cargar = () => getDashboard()
      .then(r => { if (r.success) { setD(r.data); setError(''); } else setError(r.message); })
      .catch(e => setError(e.response?.data?.message || e.message));
    cargar();
    const alVolver = () => { if (document.visibilityState === 'visible') cargar(); };
    window.addEventListener('focus', alVolver);
    document.addEventListener('visibilitychange', alVolver);
    return () => { window.removeEventListener('focus', alVolver); document.removeEventListener('visibilitychange', alVolver); };
  }, []);

  if (error) return <div className="alert alert-warning">{error}</div>;
  if (!d) return <div className="p-4 text-muted">Cargando indicadores…</div>;

  const pob = d.poblacion || { asignada: 0, en_nt: 0, pendiente: 0, total: 0 };
  // Grupos que suman el total. «Guardar Nota Técnica» asigna la población (userAsignado = Código NT),
  // así que «asignada» = ya está en una NT. «En NT sin asignar» solo aparece si queda población en
  // una NT sin marcar (NT antiguas); si es 0, no se muestra.
  const dataPob = [
    { name: 'Asignada a NT', value: pob.asignada || 0, color: C.principal, ayuda: 'Con Código NT (userAsignado)' },
    { name: 'En NT sin asignar', value: pob.en_nt || 0, color: C.en_nt, ayuda: 'En una NT, pero sin Código NT marcado' },
    { name: 'Pendiente por asignar', value: pob.pendiente || 0, color: C.pendiente, ayuda: 'Sin nota técnica' },
  ].filter(p => p.name !== 'En NT sin asignar' || p.value > 0);
  const porcionesPob = dataPob.filter(p => p.value > 0).length;
  // Población por régimen (S / C); un régimen distinto se muestra tal cual
  const porRegimen = (d.por_regimen || []).map(r => {
    const reg = REGIMEN[String(r.regimen || '').trim().toLowerCase()];
    return { ...r, etiqueta: reg ? `${reg.corto} · ${reg.nombre}` : r.regimen, color: reg?.color || C.eje,
             pct: pct(r.n, pob.total) };
  });
  // Solo presentación: nombre legible del estado y del mes
  // Estados ordenados según el ciclo de vida (no por cantidad), con su etapa
  const ordenCiclo = (e) => { const i = ESTADOS_CICLO.indexOf(e); return i < 0 ? 99 : i; };
  const porEstado = (d.por_estado || []).map(e => ({ ...e, etiqueta: etiquetaConEtapa(e.estado) }))
    .sort((a, b) => ordenCiclo(a.estado) - ordenCiclo(b.estado));
  // Siempre llegan los 6 meses (con 0 en los meses sin NT)
  const porMes = (d.nt_por_mes || []).map(m => ({ ...m, etiqueta: fmtMes(m.mes) }));
  const ntSeisMeses = porMes.reduce((s, m) => s + (m.n || 0), 0);
  // Fecha del día con solo la primera letra en mayúscula ("Sábado, 21 de noviembre de 2026")
  const hoyTxt = new Date().toLocaleDateString('es-CO', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  const hoy = hoyTxt.charAt(0).toUpperCase() + hoyTxt.slice(1);

  return (
    <div>
      {/* Encabezado: título y fecha del día (sin texto descriptivo) */}
      <div className="pag-encab">
        <div>
          <h5 className="fw-bold mb-0">
            <i className="fas fa-gauge-high me-2 text-secondary"></i>Dashboard · {usuario?.nombre}
          </h5>
        </div>
        <div className="pag-fecha"><i className="far fa-calendar me-1"></i>{hoy}</div>
      </div>

      {/* Tarjetas KPI: etiqueta a la izquierda y valor a la derecha (componente Kpi) */}
      <div className="row g-2 mb-3">
        <div className="col-6 col-md-3">
          <Kpi icono="fa-file-lines" etiqueta="Notas Técnicas" valor={fmtNum(d.total_nt)} ayuda="Total registradas" />
        </div>
        <div className="col-6 col-md-3">
          {/* NT con contrato = Concertada, En evaluación o Evaluada (antes la etiqueta era «Concertadas+») */}
          <Kpi icono="fa-handshake" etiqueta="NT con contrato" valor={fmtNum(d.nt_concertadas)} claseValor="text-success"
               ayuda={`${pct(d.nt_concertadas, d.total_nt)} del total · concertadas y en evaluación`} />
        </div>
        <div className="col-6 col-md-3">
          {/* Valor de TODAS las NT (incluye las que aún están en proyección); la ayuda muestra cuánto
              corresponde a NT con contrato */}
          <Kpi icono="fa-sack-dollar" etiqueta="Costo total NT" valor={fmtCOP(d.costo_total)}
               claseValor="metric-val-sm" ayuda={`Con contrato: ${fmtCOP(d.costo_contrato)}`} />
        </div>
        <div className="col-6 col-md-3">
          {/* Pendiente = 0 → aviso corto en lugar del «0» (se evalúa el dato real, no el 0 por defecto) */}
          <Kpi icono="fa-users" etiqueta="Pob. pendiente"
               valor={sinPendiente(d.poblacion?.pendiente) ? <AvisoSinPendiente corto /> : fmtNum(pob.pendiente)}
               claseValor="text-danger"
               ayuda={`de ${fmtNum(pob.total)} registros`} />
        </div>
      </div>

      <div className="row g-2">
        {/* NT por estado: barras horizontales para que los nombres de estado se lean completos */}
        <div className="col-md-7">
          <TarjetaGrafica titulo="NT por estado" vacio={!porEstado.length}>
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

        {/* Población: con contrato / en NT sin contrato / sin NT. Dona con el total en el centro y leyenda con cifras */}
        <div className="col-md-5">
          <TarjetaGrafica titulo="Población susceptible" vacio={!pob.total}>
            <div className="graf-dona">
              <div className="graf-dona-graf">
                <ResponsiveContainer width="100%" height={190}>
                  <PieChart>
                    {/* Solo las porciones con valor (una porción en 0 dejaba un hueco); separación si hay varias */}
                    <Pie data={dataPob.filter(p => p.value > 0)} dataKey="value" nameKey="name" innerRadius={58} outerRadius={82}
                         paddingAngle={porcionesPob > 1 ? 2 : 0} stroke="none" startAngle={90} endAngle={-270}>
                      {dataPob.filter(p => p.value > 0).map(p => <Cell key={p.name} fill={p.color} />)}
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
                  <li key={p.name} title={p.ayuda}>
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

        {/* NT por mes: columnas con el color principal; siempre los 6 meses, con 0 en los meses sin NT */}
        <div className="col-md-7">
          <TarjetaGrafica titulo="NT creadas por mes" descripcion={`Últimos 6 meses · ${fmtNum(ntSeisMeses)} NT`} vacio={!ntSeisMeses}>
            <ResponsiveContainer width="100%" height={210}>
              <BarChart data={porMes} margin={{ top: 18, right: 16, left: -12, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={C.rejilla} />
                <XAxis dataKey="etiqueta" tick={{ fontSize: 11, fill: C.eje }} axisLine={{ stroke: C.rejilla }} tickLine={false} />
                <YAxis {...ejeConteo(porMes)} tick={{ fontSize: 11, fill: C.eje }} axisLine={false} tickLine={false} />
                <Tooltip {...tooltipProps} formatter={(v) => [fmtNum(v), 'NT creadas']} />
                <Bar dataKey="n" fill={C.principal} radius={[4, 4, 0, 0]} maxBarSize={44}>
                  {/* Sin rótulo «0» encima de los meses vacíos */}
                  <LabelList dataKey="n" position="top" formatter={(v) => (v ? fmtNum(v) : '')}
                             style={{ fontSize: 11, fill: '#18181b', fontWeight: 600 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </TarjetaGrafica>
        </div>

        {/* Población por régimen (S / C): barras horizontales con cantidad y porcentaje (el backend ya lo enviaba
            y no se mostraba) */}
        <div className="col-md-5">
          <TarjetaGrafica titulo="Población por régimen" vacio={!porRegimen.length}>
            <ResponsiveContainer width="100%" height={210}>
              <BarChart data={porRegimen} layout="vertical" margin={{ top: 4, right: 96, left: 4, bottom: 4 }}>
                <CartesianGrid horizontal={false} stroke={C.rejilla} />
                <XAxis type="number" {...ejeConteo(porRegimen)} tick={{ fontSize: 11, fill: C.eje }} axisLine={false} tickLine={false}
                       tickFormatter={fmtNum} />
                <YAxis type="category" dataKey="etiqueta" width={110} tick={{ fontSize: 12, fill: C.tinta2 }} axisLine={false} tickLine={false} />
                <Tooltip {...tooltipProps} formatter={(v) => [`${fmtNum(v)} (${pct(v, pob.total)})`, 'Registros']} />
                <Bar dataKey="n" radius={[0, 4, 4, 0]} barSize={22}>
                  {porRegimen.map(r => <Cell key={r.regimen} fill={r.color} />)}
                  {/* Cantidad y porcentaje a la derecha de cada barra */}
                  <LabelList dataKey="n" position="right" content={({ x, y, width, height, index }) => (
                    <text x={x + width + 6} y={y + height / 2} dy={4} fontSize={11} fill="#18181b" fontWeight={600}>
                      {fmtNum(porRegimen[index]?.n)} <tspan fill={C.eje} fontWeight={400}>· {porRegimen[index]?.pct}</tspan>
                    </text>)} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </TarjetaGrafica>
        </div>
      </div>
    </div>
  );
}
