import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarNtEvaluadas } from '../../api/ntEvaluadas';
import TotalFilas from '../../components/TotalFilas';
import FiltroAnio, { ANIO_INICIAL, conAnio } from '../../components/FiltroAnio';
import Semaforo from '../../components/evaluacion/Semaforo';
import EstadoNT from '../../components/ciclo/EstadoNT';
// Departamento + municipio del catálogo único del sistema (el mismo de Prestadores y Concertación)
import FiltroGeo from '../../components/FiltroGeo';
import CeldaPrestador from '../../components/CeldaPrestador';

const fecha = (s) => (s ? String(s).slice(0, 10) : '—');
const fechaHora = (s) => (s ? new Date(s).toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric',
  hour: '2-digit', minute: '2-digit' }) : '—');
const FILTRO_VACIO = { q: '', depto: '', mun: '', resultado: '' };

/**
 * Submódulo «NT Evaluadas» (menú Evaluación NT → NT Evaluadas): CONSULTA en solo lectura de las
 * notas técnicas ya «Evaluadas». Lo maneja un rol diferente al que evalúa (Supervisión +
 * Administrador; permiso nt_evaluadas, validado también en el servidor).
 *   · Filtros en una fila: [Año] [Buscar NT/prestador] [Departamento] [Municipio] [Resultado] [Limpiar]
 *     «Resultado» hace las veces del filtro de estado: todas las NT aquí están «Evaluadas».
 *   · Resultado = cumplimiento de la evaluación trimestral cerrada más reciente (mismo semáforo
 *     de Evaluación NT). Cada chip de trimestre abre la evaluación en solo lectura.
 */
export default function ListaNtEvaluadas() {
  const navigate = useNavigate();
  const [notas, setNotas] = useState([]);
  const [resultados, setResultados] = useState({});   // { verde: 'Cumple', … } (definidos en el backend)
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');
  const [anio, setAnio] = useState(ANIO_INICIAL);      // año de la NT (código NT); '' = Todos
  const [f, setF] = useState(FILTRO_VACIO);
  const [qDeb, setQDeb] = useState('');


  // Búsqueda con espera (no consulta en cada tecla)
  useEffect(() => { const t = setTimeout(() => setQDeb(f.q.trim()), 300); return () => clearTimeout(t); }, [f.q]);

  const cargar = useCallback(() => {
    setCargando(true); setMsg('');
    const params = {};
    if (qDeb) params.q = qDeb;
    if (f.depto) params.depto = f.depto;
    if (f.mun) params.mun = f.mun;
    if (f.resultado) params.resultado = f.resultado;
    listarNtEvaluadas(conAnio(params, anio)).then(r => {
      if (!r.success) { setMsg(r.message); return; }
      setNotas(r.data.notas); setResultados(r.data.resultados || {});
    }).catch(e => setMsg(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [qDeb, f.depto, f.mun, f.resultado, anio]);
  useEffect(() => { cargar(); }, [cargar]);

  const hayFiltros = f.q || f.depto || f.mun || f.resultado;

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que deja la barra de filtros
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-clipboard-list me-2 text-secondary"></i>NT Evaluadas</h5>
        <span className="ms-2 text-muted" style={{ fontSize: '.78rem' }}>Consulta de las notas técnicas evaluadas (solo lectura)</span>
        <TotalFilas total={notas.length} cargando={cargando} />
      </div>

      {msg && <div className="alert alert-warning py-2"><i className="fas fa-triangle-exclamation me-2"></i>{msg}</div>}

      {/* Filtros en UNA fila responsive (como el resto del sistema) */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        <FiltroAnio valor={anio} onChange={setAnio} />
        <input type="text" className="form-control form-control-sm" style={{ width: 260 }} value={f.q}
               placeholder="🔍 Buscar NT o prestador…" onChange={e => setF({ ...f, q: e.target.value })} aria-label="Buscar" />
        {/* Departamento + Municipio (dependiente) del prestador: catálogo único del sistema */}
        <FiltroGeo depto={f.depto} mun={f.mun} onChange={(depto, mun) => setF({ ...f, depto, mun })} />
        {/* Resultado de la evaluación (semáforo): reemplaza el filtro de estado en este submódulo */}
        <select className="form-select form-select-sm" style={{ width: 170 }} value={f.resultado}
                onChange={e => setF({ ...f, resultado: e.target.value })} aria-label="Resultado">
          <option value="">Todos los resultados</option>
          {Object.entries(resultados).map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
        {hayFiltros && (
          <button className="btn btn-sm btn-outline-secondary" onClick={() => setF(FILTRO_VACIO)}>
            <i className="fas fa-eraser me-1"></i>Limpiar</button>)}
      </div>

      {/* Alto fijo (tabla-scroll): igual que las demás tablas del sistema */}
      {/* tbl-scroll-x: barra horizontal visible; minWidth deja espacio a Departamento/Municipio */}
      <div className="tbl-scroll tabla-scroll tbl-scroll-x">
        <table className="table table-hover s-tbl tabla-acciones-fija" style={{ minWidth: 1380 }}>
          <thead><tr>
            <th>Código NT</th><th>Prestador</th><th>Departamento</th><th>Municipio</th><th>N.º contrato</th><th>Estado</th>
            <th>Resultado</th><th>Fecha de evaluación</th><th>Evaluador</th><th>Evaluaciones</th><th>Acciones</th>
          </tr></thead>
          <tbody>
            {!cargando && notas.length === 0 && (
              <tr><td colSpan={11} className="text-center py-4 text-muted">
                <i className="fas fa-clipboard-list fa-2x d-block mb-2 opacity-25"></i>
                {hayFiltros || anio
                  ? <>No hay notas técnicas evaluadas{anio ? ` del año ${anio}` : ''} con los filtros aplicados.</>
                  : <>Aún no hay notas técnicas evaluadas.<br /><span className="small">Aparecen aquí cuando el evaluador finaliza su evaluación en «Evaluación NT».</span></>}
              </td></tr>)}
            {notas.map(n => {
              const ultima = n.evaluaciones[0];
              return (
                <tr key={n.id}>
                  <td><code>{n.codigo_nt}</code></td>
                  {/* Prestador: nombre y, debajo, su código de habilitación (texto pequeño y gris) */}
                  <CeldaPrestador nombre={n.prestador} codigo={n.codigo_habilitacion} ancho={240} />
                  <td className="text-nowrap">{n.departamento || '—'}</td>
                  <td className="text-nowrap">{n.municipio || '—'}</td>
                  <td>{n.numero_contrato
                    ? <span className="badge bg-success-subtle text-success border border-success-subtle">{n.numero_contrato}</span>
                    : <span className="text-muted">—</span>}</td>
                  <td className="text-nowrap"><EstadoNT estado={n.estado} /></td>
                  {/* Resultado: semáforo + texto (Cumple / Parcial / No cumple) del último trimestre cerrado */}
                  <td className="text-nowrap">
                    {n.cumplimiento != null
                      ? <><Semaforo valor={n.cumplimiento} semaforo={n.semaforo} titulo={`Último trimestre cerrado: ${n.periodo_resultado}`} />
                          <span className="ms-1 small">{n.resultado}</span></>
                      : <span className="text-muted small">Sin resultado</span>}
                  </td>
                  <td className="text-nowrap">{fechaHora(n.fecha_evaluacion)}</td>
                  <td className="text-nowrap">{n.evaluador || '—'}</td>
                  {/* Evaluaciones trimestrales cerradas: clic → detalle en solo lectura */}
                  <td>
                    <div className="d-flex flex-wrap gap-1">
                      {n.evaluaciones.length === 0 && <span className="text-muted small">—</span>}
                      {n.evaluaciones.map(e => (
                        <button key={e.id} type="button" className="eval-chip" onClick={() => navigate(`/evaluacion/evaluadas/${e.id}`)}
                                title={`Trimestre ${e.trimestre} de ${e.anio} · cerrada el ${fecha(e.cerrada_at)}`}>
                          <strong>T{e.trimestre} {e.anio}</strong>
                          <Semaforo valor={e.cumplimiento} semaforo={e.semaforo} />
                        </button>))}
                    </div>
                  </td>
                  <td>
                    <button className="btn btn-xs btn-outline-secondary" disabled={!ultima}
                            title={ultima ? 'Ver la evaluación (solo lectura)' : 'Sin evaluaciones'}
                            onClick={() => navigate(`/evaluacion/evaluadas/${ultima.id}`)}>
                      <i className="fas fa-eye me-1"></i>Ver</button>
                  </td>
                </tr>);
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
