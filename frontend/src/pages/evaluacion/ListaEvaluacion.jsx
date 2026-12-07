import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { listarNotasEvaluar, finalizarEvaluacionNT } from '../../api/evaluacion';
import TotalFilas from '../../components/TotalFilas';
import FiltroAnio, { ANIO_INICIAL, conAnio } from '../../components/FiltroAnio';
import FiltroGeo from '../../components/FiltroGeo';
import CeldaPrestador from '../../components/CeldaPrestador';
import Semaforo from '../../components/evaluacion/Semaforo';
import ModalCalcularEvaluacion from '../../components/evaluacion/ModalCalcularEvaluacion';
import EstadoNT from '../../components/ciclo/EstadoNT';

const fecha = (s) => (s ? String(s).slice(0, 10) : '—');

/**
 * Submódulo «Evaluación NT» (menú Evaluación NT → Evaluación NT): REALIZAR la evaluación
 * (etapa ③ del ciclo de vida). Rol: Evaluación + Administrador (permiso evaluacion_nt).
 * Muestra SOLO las NT pendientes de evaluar («En evaluación»), con sus evaluaciones trimestrales;
 * las ya «Evaluadas» se consultan en el submódulo «NT Evaluadas» (otro rol).
 * «Evaluar» abre la ventana de cálculo (año, trimestre, meses, RIPS); al terminar se abre
 * la evaluación. Cada chip (ej. «T2 2026 · 87,5 %») abre esa evaluación.
 * «Finalizar» cierra el ciclo: la NT pasa a «Evaluada» (requiere evaluaciones cerradas; queda en
 * auditoria_log) y sale de esta lista hacia «NT Evaluadas».
 */
export default function ListaEvaluacion() {
  const navigate = useNavigate();
  const { puede } = useAuth();
  const puedeCalcular = puede('evaluacion_nt', 'crear');
  const puedeFinalizar = puede('evaluacion_nt', 'editar');
  const [notas, setNotas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');
  const [aviso, setAviso] = useState('');
  const [q, setQ] = useState('');
  // Año de la NT (código NT); por defecto 2027, '' = «Todos»
  const [anio, setAnio] = useState(ANIO_INICIAL);
  // (Sin filtro de estado: aquí todas las NT están «En evaluación»)
  // Departamento / municipio del prestador (catálogo único); se filtran en el backend
  const [geo, setGeo] = useState({ depto: '', mun: '' });
  const [evaluar, setEvaluar] = useState(null);     // NT para la ventana de cálculo
  const [finalizar, setFinalizar] = useState(null); // NT para confirmar «Finalizar evaluación»
  const [procesando, setProcesando] = useState(false);

  // Requisitos para finalizar (los mismos que valida el backend)
  const requisitosFinalizar = (n) => {
    const borradores = n.evaluaciones.filter(e => e.estado === 'BORRADOR');
    const cerradas = n.evaluaciones.filter(e => e.estado === 'CERRADA');
    if (borradores.length) return `Cierre antes las evaluaciones en borrador (${borradores.map(e => `T${e.trimestre} ${e.anio}`).join(', ')}).`;
    if (!cerradas.length) return 'Requiere al menos una evaluación trimestral cerrada.';
    return null;
  };
  async function confirmarFinalizar() {
    setProcesando(true); setMsg('');
    try {
      const r = await finalizarEvaluacionNT(finalizar.id);
      if (r.success) { setAviso(r.message); setFinalizar(null); cargar(); } else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setProcesando(false); }
  }

  const cargar = useCallback(() => {
    setCargando(true); setMsg('');
    const params = {};
    if (geo.depto) params.depto = geo.depto;
    if (geo.mun) params.mun = geo.mun;
    listarNotasEvaluar(conAnio(params, anio)).then(r => r.success ? setNotas(r.data) : setMsg(r.message))
      .catch(e => setMsg(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [anio, geo]);   // al cambiar el año, el departamento o el municipio se recarga la lista
  useEffect(() => { cargar(); }, [cargar]);

  // Búsqueda en pantalla por código de NT, prestador o contrato
  const t = q.trim().toLowerCase();
  const visibles = t ? notas.filter(n => [n.codigo_nt, n.prestador, n.numero_contrato, n.municipio]
    .some(v => String(v || '').toLowerCase().includes(t))) : notas;

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que deja la búsqueda
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-clipboard-check me-2 text-secondary"></i>Evaluación NT</h5>
        <span className="ms-2 text-muted" style={{ fontSize: '.78rem' }}>Programado de la NT frente a lo ejecutado según RIPS</span>
      </div>

      {msg && <div className="alert alert-warning py-2"><i className="fas fa-triangle-exclamation me-2"></i>{msg}</div>}
      {aviso && (
        <div className="alert alert-success py-2 d-flex align-items-center">
          <i className="fas fa-circle-check me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}

      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        {/* Año de la NT (2027–2035 + Todos; por defecto 2027) */}
        <FiltroAnio valor={anio} onChange={setAnio} />
        <input type="text" className="form-control form-control-sm" style={{ width: 300 }} value={q}
               placeholder="🔍 Buscar NT, prestador, contrato o municipio…" onChange={e => setQ(e.target.value)}
               aria-label="Buscar" />
        {/* Departamento + Municipio (dependiente) del prestador: catálogo único del sistema */}
        <FiltroGeo depto={geo.depto} mun={geo.mun} onChange={(depto, mun) => setGeo({ depto, mun })} />
        {(q || geo.depto) && <button className="btn btn-sm btn-outline-secondary" onClick={() => { setQ(''); setGeo({ depto: '', mun: '' }); }}>
          <i className="fas fa-eraser me-1"></i>Limpiar</button>}
        {/* Total de NT mostradas (con la búsqueda aplicada) */}
        <TotalFilas total={visibles.length} cargando={cargando} />
      </div>

      {/* Alto fijo (tabla-scroll): igual que las demás tablas del sistema */}
      {/* tbl-scroll-x: barra horizontal visible; minWidth deja espacio a Departamento/Municipio */}
      <div className="tbl-scroll tabla-scroll tbl-scroll-x">
        <table className="table table-hover s-tbl tabla-acciones-fija" style={{ minWidth: 1330 }}>
          <thead><tr>
            <th>Código NT</th><th>Prestador</th><th>Departamento</th><th>Municipio</th><th>N.º contrato</th><th>Vigencia del contrato</th>
            <th className="text-center">Actividades</th><th>Estado</th><th>Evaluaciones</th><th>Acciones</th>
          </tr></thead>
          <tbody>
            {!cargando && visibles.length === 0 && (
              <tr><td colSpan={10} className="text-center py-4 text-muted">
                <i className="fas fa-clipboard-list fa-2x d-block mb-2 opacity-25"></i>
                {(q || geo.depto) ? 'Ninguna NT coincide con los filtros.'
                   : <>No hay notas técnicas pendientes de evaluar.<br /><span className="small">Llegan aquí cuando Concertación pasa una NT «Concertada» (con N.º Contrato) con «Evaluación».</span></>}</td></tr>)}
            {visibles.map(n => (
              <tr key={n.id}>
                <td><code>{n.codigo_nt}</code></td>
                {/* Prestador: nombre y, debajo, su código de habilitación (texto pequeño y gris) */}
                <CeldaPrestador nombre={n.prestador} codigo={n.codigo_habilitacion} ancho={260} />
                <td className="text-nowrap">{n.departamento || '—'}</td>
                <td className="text-nowrap">{n.municipio || '—'}</td>
                <td>{n.numero_contrato
                  ? <span className="badge bg-success-subtle text-success border border-success-subtle">{n.numero_contrato}</span>
                  : <span className="text-muted">Sin número</span>}</td>
                <td className="text-nowrap">{n.fecha_inicio ? `${fecha(n.fecha_inicio)} a ${fecha(n.fecha_fin)}` : '—'}</td>
                <td className="text-center">{n.actividades}</td>
                <td className="text-nowrap"><EstadoNT estado={n.estado} /></td>
                {/* Evaluaciones por trimestre: clic → abrir la evaluación */}
                <td>
                  <div className="d-flex flex-wrap gap-1">
                    {n.evaluaciones.length === 0 && <span className="text-muted small">Sin evaluar</span>}
                    {n.evaluaciones.map(e => (
                      <button key={e.id} type="button" className="eval-chip" onClick={() => navigate(`/evaluacion/${e.id}`)}
                              title={`Trimestre ${e.trimestre} de ${e.anio} · ${e.estado === 'CERRADA' ? 'Cerrada' : 'Borrador'}`}>
                        <strong>T{e.trimestre} {e.anio}</strong>
                        <Semaforo valor={e.cumplimiento} semaforo={e.semaforo} />
                        {e.estado === 'CERRADA' && <i className="fas fa-lock" aria-label="Cerrada"></i>}
                      </button>))}
                  </div>
                </td>
                <td>
                  {/* En evaluación: Evaluar y Finalizar · Evaluada: ciclo completo, solo consulta */}
                  {n.estado === 'EN_EVALUACION' ? (
                    <div className="d-flex gap-1 flex-nowrap">
                      {puedeCalcular && (
                        <button className="btn btn-xs btn-primary" onClick={() => setEvaluar(n)} title="Cargar RIPS y calcular el cumplimiento">
                          <i className="fas fa-calculator me-1"></i>Evaluar</button>)}
                      {puedeFinalizar && (
                        <button className="btn btn-xs btn-outline-success" onClick={() => setFinalizar(n)}
                                disabled={!!requisitosFinalizar(n)} title={requisitosFinalizar(n) || 'Marcar la NT como Evaluada (cierra el ciclo)'}>
                          <i className="fas fa-flag-checkered me-1"></i>Finalizar</button>)}
                      {!puedeCalcular && !puedeFinalizar && <span className="text-muted small">Solo consulta</span>}
                    </div>
                  ) : <span className="text-muted small"><i className="fas fa-lock me-1"></i>Ciclo completo</span>}
                </td>
              </tr>))}
          </tbody>
        </table>
      </div>

      {evaluar && (
        <ModalCalcularEvaluacion nota={evaluar} onCerrar={() => setEvaluar(null)}
          onHecho={(ev) => { setEvaluar(null); navigate(`/evaluacion/${ev.id}`); }} />)}

      {/* Confirmación de «Finalizar evaluación»: ③ En evaluación → Evaluada */}
      {finalizar && (
        <div className="modal-backdrop-sontec">
          <div className="modal-sontec" style={{ maxWidth: 520 }} role="dialog" aria-modal="true">
            <div className="modal-sontec-head"><strong><i className="fas fa-flag-checkered me-2"></i>Finalizar evaluación · {finalizar.codigo_nt}</strong>
              <button className="btn-close" onClick={() => setFinalizar(null)} aria-label="Cerrar"></button></div>
            <div className="modal-sontec-body small">
              <p className="mb-2">La NT quedará <strong>Evaluada</strong> y su ciclo de vida completo
                (Proyección → Concertación → Evaluación), con {finalizar.evaluaciones.filter(e => e.estado === 'CERRADA').length} evaluación(es) trimestral(es) cerrada(s).</p>
              <div className="alert alert-warning py-2 mb-0"><i className="fas fa-lock me-1"></i>Después no se podrán agregar ni modificar evaluaciones de esta NT.
                Saldrá de esta lista y se consultará en <strong>NT Evaluadas</strong>.</div>
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setFinalizar(null)}>Cancelar</button>
              <button className="btn btn-sm btn-success" disabled={procesando} onClick={confirmarFinalizar}>
                <i className="fas fa-flag-checkered me-1"></i>{procesando ? 'Finalizando…' : 'Finalizar evaluación'}</button>
            </div>
          </div>
        </div>)}
    </div>
  );
}
