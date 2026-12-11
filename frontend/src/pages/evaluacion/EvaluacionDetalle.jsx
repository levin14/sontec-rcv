import { useEffect, useMemo, useState, useCallback } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { obtenerEvaluacion, guardarEvaluacion, cerrarEvaluacion, diagnosticarActividad,
         descargarExcelEvaluacion, listarNotasEvaluar } from '../../api/evaluacion';
import Kpi from '../../components/Kpi';
// Descarga con el nombre del backend (Código NT + código DANE del prestador) y aviso si falta el DANE
import { AVISO_SIN_DANE, guardarExcel } from '../../utils/descargaExcel';
import TotalFilas from '../../components/TotalFilas';
import Semaforo, { fmtPct } from '../../components/evaluacion/Semaforo';
import ModalCalcularEvaluacion from '../../components/evaluacion/ModalCalcularEvaluacion';
import { CicloNT } from '../../components/ciclo/EstadoNT';
import { obtenerEvaluacionConsulta, diagnosticarActividadConsulta, descargarExcelConsulta } from '../../api/ntEvaluadas';

// Endpoints según el submódulo: «Evaluación NT» (evaluar) o «NT Evaluadas» (consulta, solo lectura).
// Cada uno tiene su propio permiso en el servidor (evaluacion_nt / nt_evaluadas).
const API_EVALUAR = { obtener: obtenerEvaluacion, diagnosticar: diagnosticarActividad, excel: descargarExcelEvaluacion };
const API_CONSULTA = { obtener: obtenerEvaluacionConsulta, diagnosticar: diagnosticarActividadConsulta, excel: descargarExcelConsulta };

const capital = (m) => (m ? m.charAt(0) + m.slice(1).toLowerCase() : '');
const fmtNum = (n, dec = 0) => Number(n || 0).toLocaleString('es-CO', { maximumFractionDigits: dec });
const fmtFecha = (s) => (s ? new Date(s).toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—');
const CRITERIO = {
  CONTRATO: 'Registros del contrato de la NT',
  NIT_MUNICIPIO: 'Registros del NIT del prestador en su municipio',
  MUNICIPIO: 'Registros del municipio del prestador',
};
const FILTRO_VACIO = { pat: '', est: '', q: '', sem: '', soloEjecucion: false };

/**
 * Evaluación de una NT (un trimestre): equivale a las pestañas de resultados de EvaluarNT.
 *   · Resultados: por actividad, PROGRAMADO mensual, EJECUTADO y % de cumplimiento por mes y del
 *     trimestre (semáforo), con observación por actividad y botón de diagnóstico.
 *   · Sin conciliar: registros RIPS que no cayeron en ninguna actividad de la NT.
 *   · Diagnóstico (ventana): en qué filtro se pierden los registros de una actividad.
 * En BORRADOR se puede recalcular, guardar observaciones y cerrar; CERRADA es de solo lectura.
 * Con `consulta` (submódulo «NT Evaluadas», /evaluacion/evaluadas/:id) TODO es de solo lectura:
 * usa los endpoints de consulta y no muestra Recalcular / Guardar / Cerrar.
 */
export default function EvaluacionDetalle({ consulta = false }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const { puede } = useAuth();
  const API = consulta ? API_CONSULTA : API_EVALUAR;
  const volverA = consulta ? '/evaluacion/evaluadas' : '/evaluacion';
  const [ev, setEv] = useState(null);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [avisoDane, setAvisoDane] = useState('');   // prestador sin código DANE (nombre del Excel)
  const [tab, setTab] = useState('res');
  const [f, setF] = useState(FILTRO_VACIO);
  const [obsGeneral, setObsGeneral] = useState('');
  const [obsAct, setObsAct] = useState({});          // { id_detalle: texto } editado en pantalla
  const [guardando, setGuardando] = useState(false);
  const [diag, setDiag] = useState(null);            // actividad para la ventana de diagnóstico
  const [recalcular, setRecalcular] = useState(null);  // NT (con sus evaluaciones) para recalcular
  const [confirmarCierre, setConfirmarCierre] = useState(false);

  const cargar = useCallback(() => {
    setError('');
    API.obtener(id).then(r => {
      if (!r.success) { setError(r.message); return; }
      setEv(r.data); setObsGeneral(r.data.observaciones || '');
      setObsAct(Object.fromEntries(r.data.detalle.map(d => [d.id, d.observacion || ''])));
    }).catch(e => setError(e.response?.data?.message || e.message));
  }, [id, consulta]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { cargar(); }, [cargar]);

  const borrador = ev?.estado === 'BORRADOR';
  // Ciclo de vida: solo se modifica mientras la NT está «En evaluación» (con la NT «Evaluada»,
  // todo queda en solo lectura; el backend aplica la misma regla). En consulta, nunca se edita.
  const ntEnEvaluacion = ev?.estado_nt === 'EN_EVALUACION';
  const puedeEditar = !consulta && borrador && ntEnEvaluacion && puede('evaluacion_nt', 'editar');
  const puedeRecalcular = !consulta && borrador && ntEnEvaluacion && puede('evaluacion_nt', 'crear');
  // Posiciones (0, 1, 2) de los meses evaluados dentro del trimestre
  const mesesEval = useMemo(() => (ev?.meses_trimestre || []).map((m, i) => ({ ...m, i })).filter(m => m.evaluado), [ev]);

  // Cambios sin guardar (observación general o por actividad)
  const sucio = !!ev && ((obsGeneral || '') !== (ev.observaciones || '')
    || ev.detalle.some(d => (obsAct[d.id] || '') !== (d.observacion || '')));

  const detalle = ev?.detalle || [];
  const estadios = useMemo(() => [...new Set(detalle.map(d => d.estadio))].sort(), [detalle]);
  const t = f.q.trim().toLowerCase();
  const visibles = detalle.filter(d =>
    (!f.pat || (d.patologia || '').replace(/^MIXTOS$/, 'MIXTO') === f.pat) && (!f.est || d.estadio === f.est)
    && (!t || d.codigo_cups.toLowerCase().includes(t) || (d.descripcion || '').toLowerCase().includes(t))
    && (!f.sem || (f.sem === 'na' ? d.cumplimiento == null : d.semaforo === f.sem))
    && (!f.soloEjecucion || d.ejecutado_total > 0));
  const hayFiltros = f.pat || f.est || f.q || f.sem || f.soloEjecucion;
  const conEjecucion = detalle.filter(d => d.ejecutado_total > 0).length;
  const totalSinConciliar = (ev?.sin_conciliar || []).reduce((s, x) => s + x.registros, 0);

  async function guardar(silencioso = false) {
    setGuardando(true); setError('');
    try {
      const cambios = Object.fromEntries(detalle.filter(d => (obsAct[d.id] || '') !== (d.observacion || ''))
        .map(d => [d.id, obsAct[d.id] || '']));
      const r = await guardarEvaluacion(ev.id, { observaciones: obsGeneral, observaciones_actividad: cambios });
      if (!r.success) { setError(r.message); return false; }
      setEv(r.data);
      if (!silencioso) setAviso('Evaluación guardada.');
      return true;
    } catch (e) { setError(e.response?.data?.message || e.message); return false; }
    finally { setGuardando(false); }
  }

  async function cerrar() {
    setConfirmarCierre(false);
    if (sucio && !(await guardar(true))) return;        // primero se guardan los cambios pendientes
    setGuardando(true);
    try {
      const r = await cerrarEvaluacion(ev.id);
      if (r.success) { setEv(r.data); setAviso('Evaluación cerrada: queda en solo lectura.'); }
      else setError(r.message);
    } catch (e) { setError(e.response?.data?.message || e.message); }
    finally { setGuardando(false); }
  }

  async function descargarExcel() {
    try {
      const resp = await API.excel(ev.id);
      // Nombre del backend: "evaluacion-NT-RCCVM-20270001-52356-2027-T1.xlsx"
      const { sinDane } = guardarExcel(resp, `evaluacion-${ev.codigo_nt}-${ev.anio}-T${ev.trimestre}.xlsx`);
      setAvisoDane(sinDane ? AVISO_SIN_DANE : '');
    } catch (e) { setError('No se pudo descargar el Excel: ' + (e.message || '')); }
  }

  // Recalcular: la ventana necesita la NT con sus evaluaciones (para avisar del borrador existente)
  async function abrirRecalcular() {
    const r = await listarNotasEvaluar();
    const nt = r.success && r.data.find(n => n.id === ev.id_nota_tecnica);
    if (nt) setRecalcular(nt); else setError('No se encontró la NT para recalcular.');
  }

  if (error && !ev) return <div className="alert alert-warning">{error}</div>;
  if (!ev) return <div className="p-4 text-muted">Cargando evaluación…</div>;

  return (
    <div>
      {/* ── Encabezado ── */}
      <div className="pag-encab">
        <div className="min-w-0">
          <h5 className="fw-bold mb-0">
            <i className="fas fa-clipboard-list me-2 text-secondary"></i>Evaluación · <code>{ev.codigo_nt}</code>
            <span className={`badge ms-2 ${borrador ? 'bg-warning-subtle text-dark border border-warning-subtle' : 'bg-secondary'}`}>
              {borrador ? 'Borrador' : <><i className="fas fa-lock me-1"></i>Cerrada</>}</span>
          </h5>
          <div className="pag-sub">
            {ev.prestador} · Contrato {ev.numero_contrato || '—'} · <strong>Trimestre {ev.trimestre} de {ev.anio}</strong>
            {' '}({mesesEval.map(m => capital(m.mes)).join(', ')})
            {(ev.fecha_desde || ev.fecha_hasta) && <> · Prestación {ev.fecha_desde || '…'} a {ev.fecha_hasta || '…'}</>}
          </div>
        </div>
        <div className="d-flex flex-wrap gap-2">
          <button className="btn btn-sm btn-outline-secondary" onClick={() => navigate(volverA)}><i className="fas fa-arrow-left me-1"></i>Volver</button>
          <button className="btn btn-sm btn-outline-secondary" onClick={descargarExcel}><i className="fas fa-file-excel me-1"></i>Excel</button>
          {puedeRecalcular && <button className="btn btn-sm btn-outline-primary" onClick={abrirRecalcular}><i className="fas fa-rotate me-1"></i>Recalcular</button>}
          {puedeEditar && <>
            <button className="btn btn-sm btn-primary" onClick={() => guardar()} disabled={guardando || !sucio}>
              <i className="fas fa-floppy-disk me-1"></i>{guardando ? 'Guardando…' : 'Guardar'}</button>
            <button className="btn btn-sm btn-outline-danger" onClick={() => setConfirmarCierre(true)} disabled={guardando}>
              <i className="fas fa-lock me-1"></i>Cerrar evaluación</button>
          </>}
        </div>
      </div>

      {/* Avance del ciclo de vida de la NT (③ Evaluación) */}
      <CicloNT estado={ev.estado_nt} />

      {error && <div className="alert alert-danger py-2"><i className="fas fa-circle-xmark me-2"></i>{error}</div>}
      {ev.estado_nt === 'EVALUADA' && (
        <div className="alert alert-secondary py-2 small"><i className="fas fa-lock me-1"></i>
          La NT está <strong>Evaluada</strong>: su ciclo de vida está completo y sus evaluaciones son de solo lectura.</div>)}
      {avisoDane && (
        <div className="alert alert-warning py-2 d-flex align-items-center">
          <i className="fas fa-triangle-exclamation me-2"></i>{avisoDane}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAvisoDane('')} aria-label="Cerrar"></button>
        </div>)}
      {aviso && (
        <div className="alert alert-success py-2 d-flex align-items-center">
          <i className="fas fa-circle-check me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}

      {/* ── Indicadores ── */}
      <div className="row g-2 mb-3">
        <div className="col-6 col-md-3">
          <Kpi icono="fa-bullseye" etiqueta="Cumplimiento global" valor={fmtPct(ev.cumplimiento)}
               claseValor={ev.semaforo === 'verde' ? 'text-success' : ev.semaforo === 'rojo' ? 'text-danger' : ''}
               estiloValor={ev.semaforo === 'amarillo' ? { color: '#7a5300' } : undefined}
               ayuda={`Verde ≥ ${ev.umbrales.verde} % · rojo < ${ev.umbrales.amarillo} %`} />
        </div>
        <div className="col-6 col-md-3">
          <Kpi icono="fa-list-check" etiqueta="Actividades con ejecución" valor={`${fmtNum(conEjecucion)} / ${fmtNum(detalle.length)}`}
               ayuda="Con al menos un registro RIPS" />
        </div>
        <div className="col-6 col-md-3">
          <Kpi icono="fa-file-medical" etiqueta="Registros RIPS" valor={fmtNum(ev.total_rips)}
               ayuda={`${fmtNum(ev.rips_conciliados)} conciliados · ${fmtNum(ev.rips_sin_conciliar)} sin conciliar`} />
        </div>
        <div className="col-6 col-md-3">
          <Kpi icono="fa-scale-balanced" etiqueta="Ejecutado / programado" valor={`${fmtNum(ev.ejecutado_total)} / ${fmtNum(ev.programado_total, 1)}`}
               claseValor="metric-val-sm" ayuda={CRITERIO[ev.criterio_cruce] || ev.criterio_cruce} />
        </div>
      </div>

      <div className="card p-3">
        {/* Observaciones generales */}
        <label className="form-label-xs" htmlFor="ev-obs">Observaciones de la evaluación</label>
        <textarea id="ev-obs" className="form-control form-control-sm mb-1" rows={2} value={obsGeneral}
                  onChange={e => setObsGeneral(e.target.value)} disabled={!puedeEditar}
                  placeholder={puedeEditar ? 'Conclusiones, hallazgos o compromisos del trimestre…' : 'Sin observaciones.'} />
        <div className="small text-muted mb-2">
          Archivo RIPS: <strong>{ev.archivo_rips || '—'}</strong> · Calculada por {ev.creada_por || '—'} el {fmtFecha(ev.created_at)}
          {ev.updated_at && <> · Última actualización: {ev.actualizada_por} el {fmtFecha(ev.updated_at)}</>}
          {ev.cerrada_at && <> · Cerrada por {ev.cerrada_por} el {fmtFecha(ev.cerrada_at)}</>}
          {sucio && <span className="text-warning ms-2"><i className="fas fa-circle-exclamation me-1"></i>Cambios sin guardar</span>}
        </div>

        {/* Pestañas (como Resultados / Sin conciliar de EvaluarNT) */}
        <ul className="nav nav-tabs mb-2">
          <li className="nav-item"><button className={`nav-link${tab === 'res' ? ' active' : ''}`} onClick={() => setTab('res')}>
            Resultados <span className="badge bg-secondary ms-1">{detalle.length}</span></button></li>
          <li className="nav-item"><button className={`nav-link${tab === 'sc' ? ' active' : ''}`} onClick={() => setTab('sc')}>
            Sin conciliar <span className="badge bg-secondary ms-1">{fmtNum(totalSinConciliar)}</span></button></li>
        </ul>

        {tab === 'res' && (<>
          <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
            <select className="form-select form-select-sm" style={{ width: 150 }} value={f.pat} onChange={e => setF({ ...f, pat: e.target.value })} aria-label="Patología">
              <option value="">Patología: todas</option><option>DM</option><option>HTA</option><option>MIXTO</option>
            </select>
            <select className="form-select form-select-sm" style={{ width: 150 }} value={f.est} onChange={e => setF({ ...f, est: e.target.value })} aria-label="Estadio">
              <option value="">Estadio: todos</option>{estadios.map(x => <option key={x}>{x}</option>)}
            </select>
            <input type="text" className="form-control form-control-sm" style={{ width: 220 }} placeholder="🔍 CUPS o servicio…"
                   value={f.q} onChange={e => setF({ ...f, q: e.target.value })} aria-label="Buscar CUPS o servicio" />
            <select className="form-select form-select-sm" style={{ width: 160 }} value={f.sem} onChange={e => setF({ ...f, sem: e.target.value })} aria-label="Cumplimiento">
              <option value="">Cumplimiento: todos</option><option value="verde">Verde (≥ 90 %)</option>
              <option value="amarillo">Amarillo (70–89 %)</option><option value="rojo">Rojo (&lt; 70 %)</option><option value="na">Sin programado</option>
            </select>
            {/* Igual que «Mostrar solo las filas con algún valor mayor que cero» de EvaluarNT */}
            <div className="form-check ms-1">
              <input className="form-check-input" type="checkbox" id="ev-solo" checked={f.soloEjecucion} onChange={e => setF({ ...f, soloEjecucion: e.target.checked })} />
              <label className="form-check-label small" htmlFor="ev-solo">Solo con ejecución</label>
            </div>
            {hayFiltros && <button className="btn btn-sm btn-outline-secondary" onClick={() => setF(FILTRO_VACIO)}><i className="fas fa-eraser me-1"></i>Limpiar</button>}
            <TotalFilas total={visibles.length} />
          </div>

          <div className="tbl-scroll tabla-scroll">
            <table className="table table-hover s-tbl tabla-acciones-fija" style={{ minWidth: 1180 + mesesEval.length * 130 }}>
              <thead>
                <tr>
                  <th>Pat.</th><th>Estadio</th><th>CUPS</th><th>Servicio / tecnología</th>
                  <th className="num" title="N° de intervenciones a realizar mensual (M de la V2 = población × frecuencia de uso ÷ período)">Programado / mes</th>
                  {mesesEval.map(m => <th key={m.mes} className="num mes-col" colSpan={2}>{capital(m.mes)}<span className="d-block fw-normal text-muted" style={{ textTransform: 'none' }}>Ejecutado · %</span></th>)}
                  <th className="num">Ejecutado trimestre</th><th>Cumplimiento</th><th>Observación</th><th></th>
                </tr>
              </thead>
              <tbody>
                {visibles.length === 0 && (
                  <tr><td colSpan={9 + mesesEval.length * 2} className="text-center py-4 text-muted">Ninguna actividad coincide con los filtros.</td></tr>)}
                {visibles.map(d => (
                  <tr key={d.id}>
                    <td>{d.patologia}</td>
                    <td className="text-nowrap">{d.estadio}</td>
                    <td><code>{d.codigo_cups}</code></td>
                    <td title={d.descripcion} style={{ maxWidth: 300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{d.descripcion}</td>
                    <td className="num">{fmtNum(d.programado_mes, 2)}</td>
                    {mesesEval.map(m => {
                      const v = [d.ejecutado_m1, d.ejecutado_m2, d.ejecutado_m3][m.i];
                      return [
                        <td key={m.mes + 'e'} className="num mes-col">{v ?? '—'}</td>,
                        <td key={m.mes + 'p'} className="num mes-col text-muted">{fmtPct(d.cumplimiento_mes[m.i])}</td>];
                    })}
                    <td className="num fw-semibold">{fmtNum(d.ejecutado_total)}</td>
                    <td><Semaforo valor={d.cumplimiento} semaforo={d.semaforo} /></td>
                    <td style={{ minWidth: 220 }}>
                      {puedeEditar
                        ? <input className="form-control form-control-sm" value={obsAct[d.id] || ''} maxLength={500}
                                 onChange={e => setObsAct(o => ({ ...o, [d.id]: e.target.value }))} aria-label={`Observación ${d.codigo_cups}`} />
                        : <span className="small">{d.observacion || '—'}</span>}
                    </td>
                    <td>
                      <button className="btn btn-xs btn-outline-secondary" title="Diagnóstico: ¿por qué da este valor?" onClick={() => setDiag(d)}>
                        <i className="fas fa-magnifying-glass-chart"></i></button>
                    </td>
                  </tr>))}
              </tbody>
            </table>
          </div>
        </>)}

        {tab === 'sc' && (<>
          <div className="d-flex align-items-center gap-2 mb-2">
            <span className="small text-muted">Registros RIPS del prestador en los meses evaluados que no coinciden con ninguna actividad de la NT
              (por patología, estadio y CUPS). Un estadio «NA» o vacío no cuenta como «SIN ESTADIO».</span>
            <TotalFilas total={(ev.sin_conciliar || []).length} detalle={`${fmtNum(totalSinConciliar)} registros RIPS`} />
          </div>
          <div className="tbl-scroll tabla-scroll">
            <table className="table table-hover s-tbl" style={{ minWidth: 700 }}>
              <thead><tr><th>Mes</th><th>Patología</th><th>Estadio</th><th>Código</th><th className="num">Registros</th></tr></thead>
              <tbody>
                {ev.sin_conciliar.length === 0 && <tr><td colSpan={5} className="text-center py-4 text-muted">Todos los registros RIPS quedaron conciliados.</td></tr>}
                {ev.sin_conciliar.map((s, i) => (
                  <tr key={i}><td>{capital(s.mes)}</td><td>{s.patologia}</td><td>{s.estadio}</td><td><code>{s.codigo}</code></td><td className="num">{fmtNum(s.registros)}</td></tr>))}
              </tbody>
            </table>
          </div>
        </>)}
      </div>

      {diag && <ModalDiagnostico ev={ev} actividad={diag} meses={mesesEval} diagnosticar={API.diagnosticar}
                                 onCerrar={() => setDiag(null)} />}
      {recalcular && (
        <ModalCalcularEvaluacion nota={recalcular} onCerrar={() => setRecalcular(null)}
          inicial={{ anio: ev.anio, trimestre: ev.trimestre, meses: mesesEval.map(m => m.mes), desde: ev.fecha_desde, hasta: ev.fecha_hasta }}
          onHecho={(nueva, msg) => { setRecalcular(null); setEv(nueva); setObsGeneral(nueva.observaciones || '');
                                     setObsAct(Object.fromEntries(nueva.detalle.map(d => [d.id, d.observacion || ''])));
                                     setAviso(msg || 'Evaluación recalculada.'); }} />)}
      {confirmarCierre && (
        <div className="modal-backdrop-sontec">
          <div className="modal-sontec" style={{ maxWidth: 480 }} role="dialog" aria-modal="true">
            <div className="modal-sontec-head"><strong><i className="fas fa-lock me-2"></i>Cerrar evaluación</strong>
              <button className="btn-close" onClick={() => setConfirmarCierre(false)} aria-label="Cerrar"></button></div>
            <div className="modal-sontec-body small">
              Al cerrar la evaluación del <strong>trimestre {ev.trimestre} de {ev.anio}</strong> ya no se podrá recalcular
              ni modificar sus observaciones.{sucio && ' Los cambios pendientes se guardarán antes de cerrar.'}
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setConfirmarCierre(false)}>Cancelar</button>
              <button className="btn btn-sm btn-danger" onClick={cerrar}><i className="fas fa-lock me-1"></i>Cerrar evaluación</button>
            </div>
          </div>
        </div>)}
    </div>
  );
}

/* Ventana de diagnóstico: aplica los filtros uno a uno (como EvaluarNT) y marca dónde cae a cero */
function ModalDiagnostico({ ev, actividad, meses, diagnosticar = diagnosticarActividad, onCerrar }) {
  const [mes, setMes] = useState(meses[0]?.mes || '');
  const [res, setRes] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!mes) return;
    setRes(null); setError('');
    diagnosticar(ev.id, actividad.id, mes).then(r => r.success ? setRes(r.data) : setError(r.message))
      .catch(e => setError(e.response?.data?.message || e.message));
  }, [ev.id, actividad.id, mes]);
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', esc);
    return () => document.removeEventListener('keydown', esc);
  }, [onCerrar]);

  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 640 }} role="dialog" aria-modal="true" aria-labelledby="diag-titulo">
        <div className="modal-sontec-head">
          <div>
            <strong id="diag-titulo"><i className="fas fa-magnifying-glass-chart me-2"></i>Diagnóstico de la actividad</strong>
            <div className="small text-muted mt-1">{actividad.patologia} · Estadio {actividad.estadio} · <code>{actividad.codigo_cups}</code> · {actividad.descripcion}</div>
          </div>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button>
        </div>
        <div className="modal-sontec-body">
          <div className="d-flex align-items-center gap-2 mb-2">
            <label className="form-label-xs mb-0" htmlFor="diag-mes">Mes</label>
            <select id="diag-mes" className="form-select form-select-sm" style={{ width: 160 }} value={mes} onChange={e => setMes(e.target.value)}>
              {meses.map(m => <option key={m.mes} value={m.mes}>{capital(m.mes)}</option>)}
            </select>
          </div>
          {error && <div className="alert alert-warning py-2">{error}</div>}
          {!res && !error && <div className="small text-muted"><span className="spinner-border spinner-border-sm me-1"></span>Analizando…</div>}
          {res && (<>
            <table className="table s-tbl mb-2">
              <thead><tr><th>Filtro aplicado</th><th className="num">Registros restantes</th></tr></thead>
              <tbody>{res.pasos.map((p, i) => (
                <tr key={i} className={p.filtro === res.culpable ? 'diag-culpable' : ''}><td>{p.filtro}</td><td className="num">{fmtNum(p.restantes)}</td></tr>))}
              </tbody>
            </table>
            <div className={`alert py-2 small mb-2 ${res.total > 0 ? 'alert-success' : 'alert-warning'}`}>
              {res.total > 0
                ? <>La actividad tiene <strong>{fmtNum(res.total)}</strong> registro(s) en {capital(mes)}.</>
                : <>Los registros se pierden en el filtro <strong>{res.culpable}</strong>. Revise si el valor en los RIPS coincide con el de la NT.</>}
            </div>
            {/* Valores que realmente trae la base (para detectar diferencias de escritura) */}
            <details className="small">
              <summary>Valores presentes en los RIPS del prestador</summary>
              {Object.entries(res.valores_bd).map(([k, vs]) => (
                <div key={k} className="mt-1"><strong className="text-capitalize">{k}:</strong> {vs.length ? vs.join(', ') : '—'}</div>))}
            </details>
          </>)}
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </div>
  );
}
