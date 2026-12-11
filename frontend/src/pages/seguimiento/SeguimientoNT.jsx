import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { listarSeguimiento, lineaTiempoNT } from '../../api/seguimiento';
import { EstadoNT } from '../../components/ciclo/EstadoNT';
import FiltroEstadoNT from '../../components/ciclo/FiltroEstadoNT';
import Kpi from '../../components/Kpi';
import TotalFilas from '../../components/TotalFilas';
import FiltroAnio, { ANIO_INICIAL, ANIOS_NT, conAnio } from '../../components/FiltroAnio';

// Año del código de una NT (NT-RCCVM-2027… → '2027'; también el prefijo anterior NT-RCV-);
// '' si no tiene el formato
const anioDeCodigo = (c) => (/^NT-(?:RCCVM|RCV)-(\d{4})/i.exec(c || '') || [])[1] || '';

// ── Formatos (es-CO) ──
const fFecha = (s) => (s ? new Date(s).toLocaleDateString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric' }) : '—');
const fFechaHora = (s) => (s ? new Date(s).toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric',
  hour: '2-digit', minute: '2-digit' }) : '—');
// Días enteros: «0 días» se muestra como «< 1 día» (ocurrió el mismo día)
const fDias = (n) => (n == null ? '—' : n === 0 ? '< 1 día' : `${n.toLocaleString('es-CO')} ${n === 1 ? 'día' : 'días'}`);

/**
 * Módulo «Seguimiento NT»: LÍNEA DE TIEMPO del ciclo de vida de una Nota Técnica.
 *   Barra superior: búsqueda por código/prestador/municipio, filtro por estado y selector de la NT
 *   (Enter en la búsqueda abre la NT si hay una sola coincidencia).
 *   Debajo, la NT seleccionada →
 *     · indicadores: días totales, días en el estado actual, avance y devoluciones
 *     · barra de avance (stepper): Creada → Concertación → Concertada →
 *       En evaluación → Evaluada (solo el nombre de cada hito y su estado: completado/actual/pendiente)
 *     · historial completo de cambios de estado
 * Se puede abrir directamente una NT con /seguimiento?nt=NT-RCCVM-20260001. Solo lectura.
 */
export default function SeguimientoNT() {
  const [sp, setSp] = useSearchParams();
  const [notas, setNotas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');
  const [q, setQ] = useState('');
  const [fEstado, setFEstado] = useState('');
  // Año de la NT (código NT). Por defecto 2027; si se abre con ?nt=, el año de esa NT
  // (o «Todos» si su año no está en la lista, p. ej. una NT de 2026).
  const [anio, setAnio] = useState(() => {
    const deNt = anioDeCodigo(sp.get('nt'));
    return !deNt ? ANIO_INICIAL : ANIOS_NT.includes(deNt) ? deNt : '';
  });
  const [selId, setSelId] = useState(null);
  const [lt, setLt] = useState(null);           // línea de tiempo de la NT seleccionada
  const [cargandoLt, setCargandoLt] = useState(false);

  // Listado de NT del año elegido (se recarga al cambiar el año). Mantiene la NT seleccionada
  // si sigue en la lista; si no, la del parámetro ?nt= o la primera.
  useEffect(() => {
    setCargando(true);
    listarSeguimiento(conAnio({}, anio)).then(r => {
      if (!r.success) { setMsg(r.message); return; }
      setNotas(r.data);
      const pedida = (sp.get('nt') || '').toUpperCase();
      setSelId(actual => {
        if (r.data.some(n => n.id === actual)) return actual;
        return (r.data.find(n => n.codigo_nt === pedida) || r.data[0])?.id ?? null;
      });
    }).catch(e => setMsg(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [anio]); // eslint-disable-line react-hooks/exhaustive-deps

  // Línea de tiempo de la NT seleccionada
  useEffect(() => {
    if (!selId) { setLt(null); return; }
    setCargandoLt(true);
    lineaTiempoNT(selId).then(r => r.success ? setLt(r.data) : setMsg(r.message))
      .catch(e => setMsg(e.response?.data?.message || e.message))
      .finally(() => setCargandoLt(false));
  }, [selId]);

  function seleccionar(n) {
    setSelId(n.id);
    setSp({ nt: n.codigo_nt }, { replace: true });   // enlace directo a la NT consultada
  }

  // Búsqueda por código de NT, prestador o municipio + filtro por estado
  const visibles = useMemo(() => {
    const t = q.trim().toLowerCase();
    return notas.filter(n => (!fEstado || n.estado === fEstado) &&
      (!t || [n.codigo_nt, n.prestador, n.municipio].some(v => String(v || '').toLowerCase().includes(t))));
  }, [notas, q, fEstado]);

  // Enter en la búsqueda: abre la NT si hay una sola coincidencia
  const alEnter = (e) => { if (e.key === 'Enter' && visibles.length === 1) seleccionar(visibles[0]); };

  return (
    <div className="card p-3 card-tabla seg-card">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-chart-line me-2 text-secondary"></i>Seguimiento NT</h5>
        <span className="ms-2 text-muted" style={{ fontSize: '.78rem' }}>Línea de tiempo del ciclo de vida de la nota técnica</span>
      </div>

      {msg && <div className="alert alert-warning py-2"><i className="fas fa-triangle-exclamation me-2"></i>{msg}</div>}

      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        {/* Año de la NT (2027–2035 + Todos; por defecto 2027): recarga las NT del selector */}
        <FiltroAnio valor={anio} onChange={setAnio} />
        <input type="text" className="form-control form-control-sm" style={{ width: 300 }} value={q}
               placeholder="🔍 Buscar por código de NT, prestador o municipio…" onChange={e => setQ(e.target.value)}
               onKeyDown={alEnter} aria-label="Buscar nota técnica" />
        {/* Estado: filtro único del sistema (lista canónica, todos los estados del ciclo).
            Compara el estado REAL de cada NT (n.estado), igual que el backend en los demás módulos. */}
        <FiltroEstadoNT modulo="seguimiento" valor={fEstado} onChange={setFEstado} />
        {/* Selector de la NT a consultar (lista las NT que cumplen la búsqueda y el estado);
            reemplaza el listado lateral. La NT seleccionada se mantiene en la lista aunque el
            filtro la excluya, para no perder la consulta en pantalla. */}
        <select className="form-select form-select-sm w-auto" style={{ maxWidth: 420 }} value={selId || ''}
                onChange={e => { const n = notas.find(x => x.id === Number(e.target.value)); if (n) seleccionar(n); }}
                aria-label="Nota técnica a consultar" disabled={cargando || !notas.length}>
          {!selId && <option value="">— Seleccione una NT —</option>}
          {selId && !visibles.some(n => n.id === selId) && notas.filter(n => n.id === selId).map(n => (
            <option key={n.id} value={n.id}>{n.codigo_nt} · {n.etiqueta_estado}</option>))}
          {visibles.map(n => (
            <option key={n.id} value={n.id}>{n.codigo_nt} · {n.etiqueta_estado} · {n.dias_total} {n.dias_total === 1 ? 'día' : 'días'}</option>))}
        </select>
        {(q || fEstado) && <button className="btn btn-sm btn-outline-secondary" onClick={() => { setQ(''); setFEstado(''); }}>
          <i className="fas fa-eraser me-1"></i>Limpiar</button>}
        <TotalFilas total={visibles.length} cargando={cargando} />
      </div>

      {!cargando && (q || fEstado) && visibles.length === 0 && (
        <div className="small text-muted mb-2"><i className="fas fa-circle-info me-1"></i>Ninguna NT coincide con la búsqueda.</div>)}

      <div className="seg-layout">
        {/* ── Línea de tiempo de la NT seleccionada ── */}
        <div className="seg-detalle">
          {cargandoLt && <div className="text-center text-muted py-5"><span className="spinner-border spinner-border-sm me-2"></span>Cargando línea de tiempo…</div>}
          {!cargandoLt && !lt && (
            <div className="text-center text-muted py-5">
              <i className="fas fa-chart-line fa-3x d-block mb-3 opacity-25"></i>
              <div className="small">{!cargando && notas.length === 0
                ? `No hay notas técnicas ${anio ? `del año ${anio}` : 'en el ciclo de vida'}.`
                : 'Seleccione una nota técnica para ver su línea de tiempo.'}</div>
            </div>)}
          {!cargandoLt && lt && <LineaTiempo lt={lt} />}
        </div>
      </div>
    </div>
  );
}

/** Detalle: encabezado, indicadores, barra de avance e historial. */
function LineaTiempo({ lt }) {
  const { nt } = lt;
  return (
    <>
      {/* Encabezado de la NT */}
      <div className="seg-cabecera">
        <div className="d-flex flex-wrap align-items-center gap-2">
          <code className="seg-codigo">{nt.codigo_nt}</code>
          <EstadoNT estado={nt.estado} conEtapa />
          {nt.numero_contrato && <span className="badge bg-success-subtle text-success border border-success-subtle">
            <i className="fas fa-file-signature me-1"></i>Contrato {nt.numero_contrato}</span>}
        </div>
        <div className="small text-muted mt-1">
          {nt.prestador} · {nt.municipio}{nt.departamento ? `, ${nt.departamento}` : ''} · Cód. hab. {nt.codigo_habilitacion}
          {nt.fecha_inicio && <> · Vigencia {fFecha(nt.fecha_inicio)} a {fFecha(nt.fecha_fin)}</>}
        </div>
      </div>

      {/* Indicadores de días */}
      <div className="row g-2 mb-2">
        <div className="col-sm-6 col-xl-3">
          <Kpi icono="fa-calendar-days" etiqueta="Días totales" valor={lt.dias_total}
               ayuda={lt.terminado ? `Hasta la evaluación (${fFecha(lt.fecha_fin_conteo)})` : `Desde la creación (${fFecha(nt.created_at)})`} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <Kpi icono="fa-hourglass-half" etiqueta={lt.terminado ? 'Ciclo completo' : 'Días en el estado actual'}
               valor={lt.terminado ? <i className="fas fa-flag-checkered"></i> : lt.dias_estado_actual}
               ayuda={lt.terminado ? 'NT evaluada' : `${lt.etiqueta_estado} desde ${fFecha(lt.desde_estado_actual)}`} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <Kpi icono="fa-bars-progress" etiqueta="Avance del ciclo" valor={`${lt.avance} %`}
               ayuda={`${lt.completados} de ${lt.hitos.length} hitos completados`} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <Kpi icono="fa-rotate-left" etiqueta="Devoluciones" valor={lt.devoluciones}
               claseValor={lt.devoluciones ? 'text-danger' : ''} ayuda="Veces que Concertación la devolvió" />
        </div>
      </div>

      {/* Barra de avance (stepper) con los hitos del ciclo */}
      <div className="seg-seccion">
        <div className="seg-titulo"><i className="fas fa-timeline me-2"></i>Línea de tiempo</div>
        <div className="seg-progreso" role="progressbar" aria-valuenow={lt.avance} aria-valuemin={0} aria-valuemax={100}
             aria-label="Avance del ciclo de vida"><span style={{ width: `${lt.avance}%` }}></span></div>
        <div className="seg-stepper-scroll">
          <ol className="seg-stepper">
            {lt.hitos.map((h, i) => (
              <li key={h.clave} className={`seg-hito seg-${h.estado}`} aria-current={h.estado === 'actual' ? 'step' : undefined}>
                <span className="seg-circulo" aria-hidden="true">
                  {h.estado === 'completado' ? <i className="fas fa-check"></i> : i + 1}
                </span>
                {/* Solo el nombre del hito; fechas, usuarios y días están en los indicadores y el historial */}
                <div className="seg-hito-titulo">{h.titulo}</div>
              </li>))}
          </ol>
        </div>
      </div>

      {/* Historial completo de cambios de estado */}
      <div className="seg-seccion mb-0">
        <div className="seg-titulo"><i className="fas fa-clock-rotate-left me-2"></i>Historial
          <TotalFilas total={lt.historial.length} /></div>
        <div className="tbl-scroll">
          <table className="table s-tbl mb-0" style={{ minWidth: 720 }}>
            <thead><tr><th>Fecha</th><th>Evento</th><th>Etapa</th><th>Usuario</th><th>Detalle</th><th className="text-end">Días desde el anterior</th></tr></thead>
            <tbody>
              {lt.historial.map((e, i) => (
                <tr key={i}>
                  <td className="text-nowrap">{fFechaHora(e.fecha)}</td>
                  <td className="text-nowrap">{e.estado === 'DEVUELTA' ? <span className="text-danger fw-semibold">{e.evento}</span> : e.evento}</td>
                  <td className="text-nowrap">{e.etapa || '—'}</td>
                  <td className="text-nowrap">{e.usuario || '—'}</td>
                  <td className="celda-corta" title={e.comentario || ''} style={{ maxWidth: 260 }}>{e.comentario || '—'}</td>
                  <td className="text-end text-nowrap">{e.dias_desde_anterior == null ? '—' : fDias(e.dias_desde_anterior)}</td>
                </tr>))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
