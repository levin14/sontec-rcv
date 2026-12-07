import { useState, useEffect, useCallback } from 'react';
import { getPrestadores, consultarPoblacion } from '../../api/notas';
import Regimen from '../../components/Regimen';
import FiltroAnio, { ANIO_INICIAL } from '../../components/FiltroAnio';
// Departamento + municipio del catálogo único del sistema (antes: valores distintos de la población)
import FiltroGeo from '../../components/FiltroGeo';
import AvisoSinPendiente, { sinPendiente } from '../../components/AvisoSinPendiente';

const ESTADOS = [
  { v: 'todos', t: 'Todos' },
  { v: 'pendiente', t: 'Pendiente por asignar' },
  { v: 'asignada', t: 'Asignada' },
  { v: 'concertada', t: 'Concertada' },
];

// Módulo Consulta Población: búsqueda de población susceptible con filtros,
// estado de asignación y paginación. Muestra el codigoSiris y la NT asignada.
export default function ConsultaPoblacion() {
  const [prestadores, setPrestadores] = useState([]);
  // anio: año de la NT asignada (código NT); por defecto 2027, '' = «Todos».
  // La población pendiente (sin NT) se muestra con cualquier año.
  const [f, setF] = useState({ depto: '', mun: '', cod: '', regimen: '', identificacion: '', estado: 'todos', anio: ANIO_INICIAL });
  const [pagina, setPagina] = useState(1);
  // conteos: { total, pendiente, asignada } con los filtros aplicados (sin el de estado)
  const [data, setData] = useState({ data: [], total: 0, pagina: 1, paginas: 1, conteos: null });
  const [cargando, setCargando] = useState(false);

  // Prestadores de la población del departamento/municipio elegidos (el backend compara normalizado).
  // «vigente»: si se cambia de departamento y municipio rápido, una respuesta vieja (p. ej. la del
  // departamento sin municipio) no debe pisar la lista del municipio elegido.
  useEffect(() => {
    let vigente = true;
    getPrestadores(f.depto, f.mun).then(r => { if (vigente && r.success) setPrestadores(r.data); });
    return () => { vigente = false; };
  }, [f.depto, f.mun]);

  // Al elegir un prestador, Departamento y Municipio se ajustan a los de su población (si está en un
  // solo municipio), así los tres filtros quedan relacionados. «Prestador» (vacío) no cambia el resto.
  function cambiarPrestador(cod) {
    const p = prestadores.find(x => x.cod_habilitacion === cod);
    setF(x => (p && Number(p.n_municipios) === 1 && p.departamento && p.municipio
      ? { ...x, cod, depto: p.departamento, mun: p.municipio }
      : { ...x, cod }));
  }

  const consultar = useCallback(() => {
    setCargando(true);
    const params = { estado: f.estado, pagina, por_pagina: 25 };
    ['depto', 'mun', 'cod', 'regimen', 'identificacion', 'anio'].forEach(k => { if (f[k]) params[k] = f[k]; });
    consultarPoblacion(params).then(r => r.success && setData(r.data)).finally(() => setCargando(false));
  }, [f, pagina]);
  // Al cambiar de página, año o estado de asignación (año y estado vuelven a la página 1 en el
  // mismo render, así se consulta una sola vez)
  useEffect(() => { consultar(); }, [pagina, f.anio, f.estado]);
  const cambiarEstado = (estado) => { setF(x => ({ ...x, estado })); setPagina(1); };

  // Estado de cada registro: pendiente = user_asignado vacío; asignada = con Código NT (en el tooltip)
  function badgeEstado(ua) {
    return ua
      ? <span className="badge bg-success-subtle text-success border border-success-subtle" title={`Código NT: ${ua}`}>Asignada</span>
      : <span className="badge bg-danger-subtle text-danger border border-danger-subtle" title="Sin nota técnica asignada">Pendiente</span>;
  }

  // Indicadores de asignación (respetan todos los filtros, incluido el año). Al pulsarlos se
  // filtra el listado por ese estado; el activo queda resaltado.
  const cnt = data.conteos;
  const INDICADORES = [
    { estado: 'pendiente', t: 'Pendiente por asignar', n: cnt?.pendiente, icono: 'fa-user-clock', clase: 'text-danger' },
    { estado: 'asignada', t: 'Asignada a NT', n: cnt?.asignada, icono: 'fa-user-check', clase: 'text-success' },
    { estado: 'todos', t: 'Total', n: cnt?.total, icono: 'fa-users', clase: '' },
  ];

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio entre filtros y paginación
    <div className="card p-3 card-tabla">
      {/* Encabezado: título · indicadores de asignación (junto al título, a su derecha).
          (Se quitó «Total: N registros»: repetía el indicador «Total».)
          flex-wrap: en pantallas angostas los indicadores bajan a la siguiente línea. */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-users me-2 text-secondary"></i>Consulta Población</h5>

        {/* Indicadores de asignación: pendiente (user_asignado vacío) / asignada (con Código NT) / total.
            Suman siempre el total; se pueden pulsar para filtrar el listado por ese estado. */}
        {cnt && (
          <div className="d-flex flex-wrap gap-2 align-items-center ms-2">
            {INDICADORES.map(i => (
              <button key={i.estado} type="button" onClick={() => cambiarEstado(i.estado)}
                      // Sin bordes (border-0): el indicador activo se distingue por el fondo (btn-secondary)
                      className={`btn btn-sm border-0 d-flex align-items-center gap-2 ${f.estado === i.estado ? 'btn-secondary' : 'btn-outline-secondary'}`}
                      title={`Ver: ${i.t.toLowerCase()}`}>
                {/* Pendiente = 0 → aviso informativo en lugar de etiqueta, «0» y porcentaje
                    (solo presentación; el botón sigue filtrando igual) */}
                {i.estado === 'pendiente' && sinPendiente(i.n)
                  ? <AvisoSinPendiente corto plano />
                  : <><i className={`fas ${i.icono}`}></i>{i.t}
                      <strong className={f.estado === i.estado ? '' : i.clase}>{Number(i.n || 0).toLocaleString('es-CO')}</strong></>}
                {i.estado !== 'todos' && !(i.estado === 'pendiente' && sinPendiente(i.n)) && <span className="opacity-75" style={{ fontSize: '.7rem' }}>
                  ({cnt.total ? ((i.n / cnt.total) * 100).toLocaleString('es-CO', { maximumFractionDigits: 1 }) : 0} %)</span>}
              </button>))}
          </div>
        )}
      </div>

      {/* Filtros */}
      {/* Todos los filtros en una sola fila (columnas flexibles) */}
      <div className="row g-2 mb-2 align-items-end">
        {/* Año de la NT asignada (2027–2035 + Todos; por defecto 2027): consulta de inmediato */}
        <div className="col-auto"><FiltroAnio valor={f.anio} onChange={a => { setF({ ...f, anio: a }); setPagina(1); }} /></div>
        {/* Departamento + Municipio (dependiente), cada uno en su columna; al cambiarlos se limpia el prestador */}
        {/* Departamento + Municipio con ancho fijo más angosto, juntos en una columna de su tamaño
            (el componente FiltroGeo no cambia) */}
        <div className="col-auto d-flex gap-2">
          <FiltroGeo anchoDepto={175} anchoMun={165} depto={f.depto} mun={f.mun} onChange={(depto, mun) => setF({ ...f, depto, mun, cod: '' })} />
        </div>
        <div className="col"><select className="form-select form-select-sm" value={f.cod}
              onChange={e => cambiarPrestador(e.target.value)}>
          <option value="">Prestador</option>
          {/* Cada opción: código de habilitación + nombre de la IPS primaria (razon_social) */}
          {prestadores.map(p => <option key={p.cod_habilitacion} value={p.cod_habilitacion}>{p.cod_habilitacion} - {p.razon_social}</option>)}
        </select></div>
        {/* Estado de asignación: ancho fijo (cabe «Pendiente por asignar»), ya no se estira */}
        <div className="col-auto"><select className="form-select form-select-sm" style={{ width: 180 }} value={f.estado}
              aria-label="Estado de asignación" onChange={e => cambiarEstado(e.target.value)}>
          {ESTADOS.map(e => <option key={e.v} value={e.v}>{e.t}</option>)}
        </select></div>
        {/* Régimen S / C: solo el ancho necesario (el resto de filtros se reparte el espacio) */}
        <div className="col-auto"><select className="form-select form-select-sm" style={{ width: 112 }} value={f.regimen}
              onChange={e => setF({ ...f, regimen: e.target.value })}>
          <option value="">Régimen</option>
          {/* Se muestra S / C; el valor enviado al backend no cambia */}
          <option value="Subsidiado">S</option><option value="Contributivo">C</option>
        </select></div>
        <div className="col"><input className="form-control form-control-sm" placeholder="🔍 Identificación"
              value={f.identificacion} onChange={e => setF({ ...f, identificacion: e.target.value })} /></div>
        <div className="col-auto"><button className="btn btn-sm btn-primary" onClick={() => { setPagina(1); consultar(); }}>
          <i className="fas fa-filter"></i></button></div>
      </div>

      {/* (Los indicadores de asignación se movieron al encabezado, a la derecha del total) */}

      {/* Filas en una sola línea + barra de desplazamiento horizontal visible.
          Alto FIJO (tabla-scroll): no depende de las filas de la página; scroll vertical interno y
          encabezado fijo. Mismo alto que todas las tablas; la paginación queda visible debajo. */}
      <div className="tbl-scroll tbl-scroll-x tabla-scroll">
        <table className="table table-hover s-tbl s-tbl-nowrap" style={{ minWidth: 1320 }}>
          <thead><tr>
            <th>Tipo</th><th>Identificación</th><th>Nombre</th><th>Sexo</th>
            <th>Prestador</th><th>Depto.</th><th>Municipio</th><th>Régimen</th><th>Patología</th><th>Estadio</th>
            <th>Creatinina</th><th>Fec. Creatinina</th><th>TFG</th>
            <th className="text-nowrap">User Asignado</th><th>N.º Contrato</th><th>Estado</th>
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={16} className="text-center py-3 text-muted">Consultando…</td></tr>}
            {!cargando && data.data.length === 0 && (
              <tr><td colSpan={16} className="text-center py-4 text-muted">Sin resultados</td></tr>)}
            {data.data.map(r => (
              <tr key={r.id}>
                <td>{r.tipo_id || '—'}</td>
                <td>{r.identificacion}</td>
                <td title={r.nombre_completo} style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.nombre_completo || '—'}</td>
                <td className="text-center">{r.genero || '—'}</td>
                {/* Prestador (IPS primaria): razón social + código de habilitación */}
                <td title={[r.cod_habilitacion, r.razon_social].filter(Boolean).join(' - ')}
                    style={{ maxWidth: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {r.razon_social || r.cod_habilitacion
                    ? <>{r.razon_social || '—'}{r.cod_habilitacion && <div className="text-muted" style={{ fontSize: '.65rem' }}>{r.cod_habilitacion}</div>}</>
                    : '—'}
                </td>
                <td>{r.departamento || '—'}</td><td>{r.municipio || '—'}</td>
                <td className="text-center"><Regimen valor={r.regimen} /></td><td>{r.patologia || '—'}</td>
                <td className="text-center text-nowrap">{r.estadio_erc || '—'}</td>
                <td className="text-center">{r.creatinina ?? '—'}</td>
                <td>{r.fecha_creatinina ? String(r.fecha_creatinina).slice(0, 10) : '—'}</td>
                <td className="text-center">{r.tfg ?? '—'}</td>
                {/* user_asignado: código de la NT asignada; si está vacío → pendiente */}
                <td className="text-nowrap">{r.user_asignado || '— Pendiente —'}</td>
                {/* N.º de contrato asociado a la NT asignada (si aplica) */}
                <td>{r.numero_contrato || '—'}</td>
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
