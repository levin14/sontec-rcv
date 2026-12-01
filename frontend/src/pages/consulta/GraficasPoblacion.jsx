import { useState, useEffect } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, LabelList, Cell,
} from 'recharts';
import { getPrestadores, getGraficasPoblacion, getGraficasGeo } from '../../api/notas';
// Departamentos y municipios: catálogo único del sistema (antes: valores distintos de la población)
import useGeo, { normGeo } from '../../hooks/useGeo';
import { regimenCorto } from '../../utils/regimen';
import Kpi from '../../components/Kpi';
import FiltroAnio from '../../components/FiltroAnio';

/* ── Colores de las gráficas tomados del tema (sontec.css), igual que en el Dashboard:
      color principal #5F9EA0 para la serie y la población asignada; rojo de estado para la pendiente ── */
const C = {
  serie: '#5F9EA0',       // serie única (conteos)
  asignada: '#5F9EA0',    // categórica 1
  pendiente: '#d03b3b',   // categórica 2 (mismo rojo de «Pob. pendiente»)
  grid: '#e7f0f1', eje: '#d7e7e7', muted: '#71717a',
  tinta: '#18181b', tinta2: '#52525b', superficie: '#ffffff',
};
const nf = (n) => Number(n || 0).toLocaleString('es-CO');
const pct = (a, t) => (t ? ((a / t) * 100).toFixed(1).replace('.', ',') + '%' : '—');
const ejeTick = { fontSize: 11, fill: C.muted };
const cursorBarra = { fill: 'rgba(95,158,160,.08)' };

// Tooltip con tinta de texto (nunca el color de la serie) y muestra del color al lado
function TooltipPob({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((s, p) => s + (Number(p.value) || 0), 0);
  return (
    <div style={{ background: C.superficie, border: `1px solid ${C.serie}`, borderRadius: 5,
                  padding: '6px 10px', fontSize: 12, boxShadow: '0 4px 12px rgba(24,24,27,.06)' }}>
      <div style={{ color: C.tinta, fontWeight: 600, marginBottom: 2 }}>{label}</div>
      {payload.map(p => (
        <div key={p.dataKey} style={{ color: C.tinta2, display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{ width: 8, height: 8, borderRadius: 2, background: p.color || p.fill, display: 'inline-block' }}></span>
          {p.name}: <strong style={{ color: C.tinta }}>{nf(p.value)}</strong>
        </div>
      ))}
      {payload.length > 1 && <div style={{ color: C.tinta2, marginTop: 2 }}>Total: <strong style={{ color: C.tinta }}>{nf(total)}</strong></div>}
    </div>
  );
}

// Tarjeta de gráfica (mismo estilo que el Dashboard): encabezado con título, subtítulo, leyenda
// y selector Gráfica / Tabla (vista accesible de los datos); cuerpo con la gráfica o la tabla.
function TarjetaGrafica({ titulo, subtitulo, filas, columnas, children, alto = 240, leyenda }) {
  const [tabla, setTabla] = useState(false);
  const vacio = !filas || filas.length === 0;
  return (
    <div className="card graf h-100">
      <div className="graf-encab">
        <div className="min-w-0">
          <div className="graf-titulo">{titulo}</div>
          {subtitulo && <div className="graf-desc">{subtitulo}</div>}
          {/* Leyenda (para 2+ series): muestra de color + texto en tinta */}
          {leyenda && !vacio && (
            <div className="graf-leyenda-linea">
              {leyenda.map(l => (
                <span key={l.t}><span className="graf-muestra" style={{ background: l.c }}></span>{l.t}</span>))}
            </div>
          )}
        </div>
        {!vacio && (
          <div className="btn-group btn-group-sm ms-auto graf-vista">
            <button className={`btn ${!tabla ? 'btn-secondary' : 'btn-outline-secondary'}`} onClick={() => setTabla(false)} title="Ver gráfica">
              <i className="fas fa-chart-column"></i></button>
            <button className={`btn ${tabla ? 'btn-secondary' : 'btn-outline-secondary'}`} onClick={() => setTabla(true)} title="Ver tabla">
              <i className="fas fa-table"></i></button>
          </div>
        )}
      </div>
      <div className="graf-cuerpo">
        {vacio ? <div className="graf-vacio"><i className="fas fa-chart-simple"></i>Sin datos para mostrar</div>
          : tabla ? (
            <div className="tbl-scroll" style={{ maxHeight: alto }}>
              <table className="table s-tbl mb-0">
                <thead><tr>{columnas.map(c => <th key={c.k} className={c.num ? 'text-end' : ''}>{c.t}</th>)}</tr></thead>
                <tbody>{filas.map((f, i) => (
                  <tr key={i}>{columnas.map(c => (
                    <td key={c.k} className={c.num ? 'text-end' : ''} style={c.num ? { fontVariantNumeric: 'tabular-nums' } : undefined}>
                      {c.num ? nf(f[c.k]) : f[c.k]}</td>))}</tr>))}
                </tbody>
              </table>
            </div>
          ) : <ResponsiveContainer width="100%" height={alto}>{children}</ResponsiveContainer>}
      </div>
    </div>
  );
}

// Columnas verticales de una sola serie (valor en la punta).
// «...tam» reenvía al BarChart el ancho/alto que inyecta ResponsiveContainer; sin eso la
// gráfica no tenía tamaño y quedaba en blanco.
function Columnas({ data, nombre = 'Personas', ...tam }) {
  return (
    <BarChart {...tam} data={data} margin={{ top: 18, right: 8, left: 0, bottom: 0 }}>
      <CartesianGrid vertical={false} stroke={C.grid} />
      <XAxis dataKey="k" tick={{ ...ejeTick, fill: C.tinta2 }} tickLine={false} axisLine={{ stroke: C.eje }} interval={0} />
      <YAxis tick={ejeTick} tickLine={false} axisLine={false} allowDecimals={false} width={36} />
      <Tooltip content={<TooltipPob />} cursor={cursorBarra} />
      <Bar dataKey="n" name={nombre} fill={C.serie} maxBarSize={32} radius={[4, 4, 0, 0]}>
        <LabelList dataKey="n" position="top" formatter={nf} style={{ fontSize: 11, fill: C.tinta, fontWeight: 600 }} />
      </Bar>
    </BarChart>
  );
}

// Barras horizontales de una sola serie (para etiquetas largas); «...tam» igual que en Columnas
function Barras({ data, nombre = 'Personas', anchoEtiqueta = 140, ...tam }) {
  return (
    <BarChart {...tam} data={data} layout="vertical" margin={{ top: 0, right: 40, left: 0, bottom: 0 }}>
      <CartesianGrid horizontal={false} stroke={C.grid} />
      <XAxis type="number" tick={ejeTick} tickLine={false} axisLine={false} allowDecimals={false} />
      <YAxis type="category" dataKey="k" tick={{ ...ejeTick, fontSize: 12, fill: C.tinta2 }} tickLine={false}
             axisLine={{ stroke: C.eje }} width={anchoEtiqueta} interval={0} />
      <Tooltip content={<TooltipPob />} cursor={cursorBarra} />
      <Bar dataKey="n" name={nombre} fill={C.serie} maxBarSize={20} radius={[0, 4, 4, 0]}>
        <LabelList dataKey="n" position="right" formatter={nf} style={{ fontSize: 11, fill: C.tinta, fontWeight: 600 }} />
      </Bar>
    </BarChart>
  );
}

// Barras horizontales APILADAS: asignada (con Código NT) + pendiente por asignar (sin NT).
// «...tam» igual que en Columnas. El total va a la derecha de la barra.
function BarrasAsignacion({ data, anchoEtiqueta = 160, ...tam }) {
  return (
    <BarChart {...tam} data={data} layout="vertical" margin={{ top: 0, right: 48, left: 0, bottom: 0 }}>
      <CartesianGrid horizontal={false} stroke={C.grid} />
      <XAxis type="number" tick={ejeTick} tickLine={false} axisLine={false} allowDecimals={false} tickFormatter={nf} />
      <YAxis type="category" dataKey="k" tick={{ ...ejeTick, fontSize: 12, fill: C.tinta2 }} tickLine={false}
             axisLine={{ stroke: C.eje }} width={anchoEtiqueta} interval={0} />
      <Tooltip content={<TooltipPob />} cursor={cursorBarra} />
      <Bar dataKey="asignada" name="Asignada" stackId="a" fill={C.asignada} maxBarSize={20}
           stroke={C.superficie} strokeWidth={1} />
      <Bar dataKey="pendiente" name="Pendiente" stackId="a" fill={C.pendiente} maxBarSize={20}
           stroke={C.superficie} strokeWidth={1} radius={[0, 4, 4, 0]}>
        <LabelList dataKey="n" position="right" formatter={nf} style={{ fontSize: 11, fill: C.tinta, fontWeight: 600 }} />
      </Bar>
    </BarChart>
  );
}

/* ── Gráfica geográfica con DRILL-DOWN (departamento → municipio) ──
   · Sin departamento elegido: una barra por DEPARTAMENTO. Al pulsar una barra se «entra» al
     departamento: se fija el filtro Departamento de la página (igual que el selector), así que
     TODAS las gráficas quedan en ese departamento.
   · Con departamento: una barra por cada MUNICIPIO de ese departamento (todos). Al pulsar un
     municipio se fija el filtro Municipio (se resalta); pulsarlo otra vez lo quita.
   · «Volver a departamentos» (o el enlace «Departamentos» de la ruta) quita el departamento.
   Cada barra: asignada (con Código NT) + pendiente por asignar. Respeta año, prestador y régimen. */
function GraficaGeo({ filtros, onEntrar, onMunicipio, onVolver }) {
  const { depto, mun, cod, regimen, anio } = filtros;
  const [geo, setGeo] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [tabla, setTabla] = useState(false);

  // Se recarga desde la API al cambiar el nivel (departamento) o los demás filtros; el municipio
  // no recarga: solo se resalta. «vigente» descarta respuestas viejas si se cambia rápido de nivel.
  useEffect(() => {
    const params = {};
    Object.entries({ depto, cod, regimen, anio }).forEach(([k, v]) => { if (v) params[k] = v; });
    let vigente = true;
    setCargando(true); setError('');
    getGraficasGeo(params)
      .then(r => { if (vigente) { if (r.success) setGeo(r.data); else setError(r.message); } })
      .catch(e => { if (vigente) setError(e.response?.data?.message || e.message); })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [depto, cod, regimen, anio]);

  const enMunicipios = geo?.nivel === 'municipio';
  const filas = geo?.data || [];
  const iguales = (a, b) => normGeo(a) === normGeo(b);
  // Clic en una barra: entrar al departamento o (des)seleccionar el municipio
  function seleccionar(k) {
    if (!k || k === 'Sin dato') return;
    if (enMunicipios) onMunicipio(iguales(k, mun) ? '' : k);
    else onEntrar(k);
  }

  return (
    <div className="card graf h-100">
      <div className="graf-encab">
        <div className="min-w-0">
          <div className="graf-titulo">
            {enMunicipios ? `Población por municipio · ${geo.departamento}` : 'Población por departamento'}
            {cargando && <i className="fas fa-spinner fa-spin ms-2 text-muted" title="Actualizando…"></i>}
          </div>
          {/* Ruta de navegación: muestra el departamento (y municipio) seleccionado */}
          <div className="graf-desc d-flex flex-wrap align-items-center gap-1">
            {enMunicipios ? (<>
              <button type="button" className="btn btn-link btn-sm p-0 align-baseline" style={{ fontSize: 'inherit' }}
                      onClick={onVolver} title="Volver a la vista por departamento">Departamentos</button>
              <i className="fas fa-chevron-right" style={{ fontSize: '.55rem' }}></i>
              <strong className="text-dark">{geo.departamento}</strong>
              {mun && <><i className="fas fa-chevron-right" style={{ fontSize: '.55rem' }}></i><strong className="text-dark">{mun}</strong></>}
              <span className="ms-1">· pulse un municipio para filtrarlo</span>
            </>) : <span>Pulse un departamento para ver sus municipios</span>}
          </div>
          {filas.length > 0 && (
            <div className="graf-leyenda-linea">
              {LEYENDA_ASIG.map(l => <span key={l.t}><span className="graf-muestra" style={{ background: l.c }}></span>{l.t}</span>)}
            </div>)}
        </div>
        <div className="ms-auto d-flex align-items-start gap-2">
          {enMunicipios && (
            <button type="button" className="btn btn-sm btn-outline-secondary" onClick={onVolver}>
              <i className="fas fa-arrow-left me-1"></i>Volver a departamentos</button>)}
          {filas.length > 0 && (
            <div className="btn-group btn-group-sm graf-vista">
              <button className={`btn ${!tabla ? 'btn-secondary' : 'btn-outline-secondary'}`} onClick={() => setTabla(false)} title="Ver gráfica">
                <i className="fas fa-chart-column"></i></button>
              <button className={`btn ${tabla ? 'btn-secondary' : 'btn-outline-secondary'}`} onClick={() => setTabla(true)} title="Ver tabla">
                <i className="fas fa-table"></i></button>
            </div>)}
        </div>
      </div>
      <div className="graf-cuerpo" style={{ opacity: cargando ? 0.55 : 1, transition: 'opacity .15s' }}>
        {error ? <div className="alert alert-warning py-2 mb-0" style={{ fontSize: '.8rem' }}>{error}</div>
          : !geo && cargando ? <div className="graf-vacio"><i className="fas fa-spinner fa-spin"></i>Cargando…</div>
          : filas.length === 0 ? <div className="graf-vacio"><i className="fas fa-chart-simple"></i>Sin datos para mostrar</div>
          : tabla ? (
            <div className="tbl-scroll" style={{ maxHeight: 420 }}>
              <table className="table s-tbl table-hover mb-0">
                <thead><tr>{colsAsig(enMunicipios ? 'Municipio' : 'Departamento').map(c =>
                  <th key={c.k} className={c.num ? 'text-end' : ''}>{c.t}</th>)}</tr></thead>
                <tbody>{filas.map(f => (
                  <tr key={f.k} onClick={() => seleccionar(f.k)} style={{ cursor: f.k === 'Sin dato' ? 'default' : 'pointer' }}
                      className={enMunicipios && iguales(f.k, mun) ? 'table-active' : ''}>
                    <td>{f.k}</td>
                    {['asignada', 'pendiente', 'n'].map(c => (
                      <td key={c} className="text-end" style={{ fontVariantNumeric: 'tabular-nums' }}>{nf(f[c])}</td>))}
                  </tr>))}
                </tbody>
              </table>
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={Math.max(140, filas.length * 30 + 40)}>
              <BarChart data={filas} layout="vertical" margin={{ top: 0, right: 56, left: 0, bottom: 0 }}
                        onClick={(e) => seleccionar(e?.activeLabel)} style={{ cursor: 'pointer' }}>
                <CartesianGrid horizontal={false} stroke={C.grid} />
                <XAxis type="number" tick={ejeTick} tickLine={false} axisLine={false} allowDecimals={false} tickFormatter={nf} />
                <YAxis type="category" dataKey="k" tick={{ ...ejeTick, fontSize: 12, fill: C.tinta2 }} tickLine={false}
                       axisLine={{ stroke: C.eje }} width={150} interval={0} />
                <Tooltip content={<TooltipPob />} cursor={cursorBarra} />
                {/* Con un municipio elegido, los demás se atenúan */}
                <Bar dataKey="asignada" name="Asignada" stackId="g" fill={C.asignada} maxBarSize={22} stroke={C.superficie} strokeWidth={1}>
                  {filas.map(f => <Cell key={f.k} fillOpacity={enMunicipios && mun && !iguales(f.k, mun) ? 0.35 : 1} />)}
                </Bar>
                <Bar dataKey="pendiente" name="Pendiente" stackId="g" fill={C.pendiente} maxBarSize={22} stroke={C.superficie}
                     strokeWidth={1} radius={[0, 4, 4, 0]}>
                  {filas.map(f => <Cell key={f.k} fillOpacity={enMunicipios && mun && !iguales(f.k, mun) ? 0.35 : 1} />)}
                  <LabelList dataKey="n" position="right" formatter={nf} style={{ fontSize: 11, fill: C.tinta, fontWeight: 600 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
      </div>
    </div>
  );
}

const colsN = (t) => [{ k: 'k', t }, { k: 'n', t: 'Personas', num: true }];
// Columnas de la vista tabla para las gráficas de asignación
const colsAsig = (t) => [{ k: 'k', t }, { k: 'asignada', t: 'Asignada', num: true },
  { k: 'pendiente', t: 'Pendiente', num: true }, { k: 'n', t: 'Total', num: true }];
const LEYENDA_ASIG = [{ t: 'Asignada', c: C.asignada }, { t: 'Pendiente por asignar', c: C.pendiente }];

// Módulo Gráficas de población: distribución de la población susceptible.
export default function GraficasPoblacion() {
  const [prestadores, setPrestadores] = useState([]);
  // anio: año del Código NT de la población asignada ('' = todos los años, valor por defecto
  // para no cambiar las cifras al entrar). La pendiente (sin NT) se cuenta con cualquier año.
  const [f, setF] = useState({ depto: '', mun: '', cod: '', regimen: '', anio: '' });
  const [d, setD] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  // Departamentos y municipios del catálogo único del sistema (municipio dependiente)
  const { departamentos: deptos, municipiosDe } = useGeo();
  const muns = municipiosDe(f.depto);

  useEffect(() => { getPrestadores(f.depto, f.mun).then(r => r.success && setPrestadores(r.data)); }, [f.depto, f.mun]);

  // Recalcula las gráficas al cambiar cualquier filtro
  useEffect(() => {
    const params = {};
    Object.entries(f).forEach(([k, v]) => { if (v) params[k] = v; });
    setCargando(true); setError('');
    getGraficasPoblacion(params)
      .then(r => r.success ? setD(r.data) : setError(r.message))
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [f]);

  const t = d?.totales || { total: 0, asignada: 0, pendiente: 0 };
  // Régimen abreviado (S / C) para la gráfica y su tabla
  const regimenAbreviado = (d?.por_regimen || []).map(x => ({ ...x, k: regimenCorto(x.k) }));
  const hayFiltros = Object.values(f).some(Boolean);

  return (
    <div>
      {/* Encabezado de la página (mismo estilo que el Dashboard) */}
      <div className="pag-encab">
        <div>
          <h5 className="fw-bold mb-0"><i className="fas fa-chart-column me-2 text-secondary"></i>Gráficas de población</h5>
          <div className="pag-sub">Distribución de la población susceptible por patología, estadio, curso de vida, sexo, régimen y municipio</div>
        </div>
        {cargando && <div className="pag-fecha"><i className="fas fa-spinner fa-spin me-1"></i>Actualizando…</div>}
      </div>

      {/* Filtros en una sola fila, con su etiqueta encima */}
      <div className="card p-3 mb-3">
        <div className="row g-2 align-items-end">
          {/* Año del Código NT (mismo filtro que Consulta Población) */}
          <div className="col-auto">
            <label className="filtros-lbl">Año NT</label>
            <FiltroAnio valor={f.anio} onChange={a => setF({ ...f, anio: a })} />
          </div>
          <div className="col-12 col-sm-6 col-lg">
            <label className="filtros-lbl">Departamento</label>
            <select className="form-select form-select-sm" value={f.depto}
                onChange={e => setF({ ...f, depto: e.target.value, mun: '', cod: '' })}>
              <option value="">Todos</option>
              {deptos.map(x => <option key={x} value={x}>{x}</option>)}
            </select>
          </div>
          <div className="col-12 col-sm-6 col-lg">
            <label className="filtros-lbl">Municipio</label>
            <select className="form-select form-select-sm" value={f.mun} disabled={!f.depto}
                onChange={e => setF({ ...f, mun: e.target.value, cod: '' })}>
              <option value="">Todos</option>
              {muns.map(x => <option key={x} value={x}>{x}</option>)}
            </select>
          </div>
          <div className="col-12 col-sm-8 col-lg">
            <label className="filtros-lbl">Prestador</label>
            <select className="form-select form-select-sm" value={f.cod}
                onChange={e => setF({ ...f, cod: e.target.value })}>
              <option value="">Todos</option>
              {prestadores.map(p => <option key={p.cod_habilitacion} value={p.cod_habilitacion}>{p.cod_habilitacion} - {p.razon_social}</option>)}
            </select>
          </div>
          {/* Régimen S / C: solo el ancho necesario (el resto de filtros se reparte el espacio) */}
          <div className="col-auto">
            <label className="filtros-lbl">Régimen</label>
            <select className="form-select form-select-sm" style={{ width: 120 }} value={f.regimen}
                onChange={e => setF({ ...f, regimen: e.target.value })}>
              <option value="">Todos</option>
              {/* Se muestra S / C; el valor enviado al backend no cambia */}
              <option value="Subsidiado">S</option><option value="Contributivo">C</option>
            </select>
          </div>
          {hayFiltros && (
            <div className="col-auto"><button className="btn btn-sm btn-outline-secondary"
                onClick={() => setF({ depto: '', mun: '', cod: '', regimen: '', anio: '' })}>
              <i className="fas fa-eraser me-1"></i>Limpiar</button></div>
          )}
        </div>
      </div>

      {error && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{error}</div>}

      {d && (<>
        {/* Indicadores: etiqueta a la izquierda y valor a la derecha (componente Kpi, igual que el Dashboard) */}
        <div className="row g-2 mb-3">
          <div className="col-6 col-md-3">
            <Kpi icono="fa-users" etiqueta="Población susceptible" valor={nf(t.total)} ayuda="Registros en la base" />
          </div>
          <div className="col-6 col-md-3">
            {/* Asignada = con Código NT en user_asignado; pendiente = sin Código NT (antes la ayuda decía «prestador») */}
            <Kpi icono="fa-user-check" etiqueta="Asignada a NT" valor={nf(t.asignada)} claseValor="text-success"
                 ayuda={f.anio ? `Con Código NT de ${f.anio}` : 'Con Código NT asignado'} />
          </div>
          <div className="col-6 col-md-3">
            <Kpi icono="fa-user-clock" etiqueta="Pendiente por asignar" valor={nf(t.pendiente)} claseValor="text-danger"
                 ayuda={`Sin nota técnica · ${pct(t.pendiente, t.total)}`} />
          </div>
          <div className="col-6 col-md-3">
            <Kpi icono="fa-percent" etiqueta="Porcentaje asignado" valor={pct(t.asignada, t.total)}
                 ayuda="Asignada / susceptible" />
          </div>
        </div>

        <div className="row g-3">
          {/* Drill-down geográfico: departamento → municipio. Entrar / volver cambia el filtro de
              Departamento (y Municipio) de la página, igual que los selectores de arriba */}
          <div className="col-12">
            <GraficaGeo filtros={f}
              onEntrar={dep => setF({ ...f, depto: dep, mun: '', cod: '' })}
              onMunicipio={m => setF({ ...f, mun: m, cod: '' })}
              onVolver={() => setF({ ...f, depto: '', mun: '', cod: '' })} />
          </div>

          {/* Patología: asignada vs pendiente (apilada, 2 series → leyenda) */}
          <div className="col-md-6">
            <TarjetaGrafica titulo="Por patología" subtitulo="Asignada vs pendiente por asignar"
              leyenda={[{ t: 'Asignada', c: C.asignada }, { t: 'Pendiente', c: C.pendiente }]}
              filas={d.por_patologia}
              columnas={[{ k: 'k', t: 'Patología' }, { k: 'asignada', t: 'Asignada', num: true }, { k: 'pendiente', t: 'Pendiente', num: true }]}>
              <BarChart data={d.por_patologia} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={C.grid} />
                <XAxis dataKey="k" tick={{ ...ejeTick, fill: C.tinta2 }} tickLine={false} axisLine={{ stroke: C.eje }} />
                <YAxis tick={ejeTick} tickLine={false} axisLine={false} allowDecimals={false} width={36} />
                <Tooltip content={<TooltipPob />} cursor={cursorBarra} />
                <Bar dataKey="asignada" name="Asignada" stackId="p" fill={C.asignada} maxBarSize={32}
                     stroke={C.superficie} strokeWidth={2} />
                <Bar dataKey="pendiente" name="Pendiente" stackId="p" fill={C.pendiente} maxBarSize={32}
                     stroke={C.superficie} strokeWidth={2} radius={[4, 4, 0, 0]} />
              </BarChart>
            </TarjetaGrafica>
          </div>

          <div className="col-md-6">
            <TarjetaGrafica titulo="Por estadio ERC" subtitulo="Enfermedad renal crónica"
              filas={d.por_estadio} columnas={colsN('Estadio')}>
              <Columnas data={d.por_estadio} />
            </TarjetaGrafica>
          </div>

          <div className="col-md-6">
            <TarjetaGrafica titulo="Por curso de vida" subtitulo="Grupos de edad" filas={d.por_curso_vida} columnas={colsN('Curso de vida')} alto={200}>
              <Barras data={d.por_curso_vida} anchoEtiqueta={150} />
            </TarjetaGrafica>
          </div>

          <div className="col-md-3">
            <TarjetaGrafica titulo="Por sexo" subtitulo="Femenino y masculino"filas={d.por_sexo} columnas={colsN('Sexo')} alto={200}>
              <Columnas data={d.por_sexo} />
            </TarjetaGrafica>
          </div>

          <div className="col-md-3">
            {/* Régimen abreviado S / C (igual que en las tablas); el nombre completo va en el subtítulo */}
            <TarjetaGrafica titulo="Por régimen" subtitulo="S = Subsidiado · C = Contributivo"
              filas={regimenAbreviado} columnas={colsN('Régimen')} alto={200}>
              <Columnas data={regimenAbreviado} />
            </TarjetaGrafica>
          </div>

          {/* (Se quitó «Por municipio» — top 10: los municipios se ven en la gráfica geográfica de
              arriba, al entrar a un departamento) */}

          {/* Prestadores con MÁS población pendiente por asignar a una NT (top 10) */}
          <div className="col-12">
            <TarjetaGrafica titulo="Pendiente por asignar por prestador" subtitulo="Los 10 prestadores con más población sin NT"
              leyenda={LEYENDA_ASIG} filas={d.por_prestador_pendiente} columnas={colsAsig('Prestador')}
              alto={Math.max(120, (d.por_prestador_pendiente?.length || 0) * 34 + 30)}>
              <BarrasAsignacion data={d.por_prestador_pendiente} anchoEtiqueta={190} />
            </TarjetaGrafica>
          </div>
        </div>
      </>)}
    </div>
  );
}
