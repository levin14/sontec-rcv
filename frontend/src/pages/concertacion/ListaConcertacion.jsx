import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarConcertacion, devolverNota, asignarContrato, enviarAEvaluacion } from '../../api/notas';
import { useAuth } from '../../context/AuthContext';
import Regimen from '../../components/Regimen';
import TotalFilas from '../../components/TotalFilas';
import EstadoNT from '../../components/ciclo/EstadoNT';
import { EDITABLE_EN } from '../../utils/cicloNT';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const fecha = (s) => (s ? String(s).slice(0, 10) : '—');

// Pestañas de estado (se cuentan sobre lo que devuelve el backend con los demás filtros).
// «Contratadas»: salieron de concertación con contrato, incluidas las ya enviadas a Evaluación NT.
const PESTANAS = [
  { v: 'todos', t: 'Todas', estados: null },
  { v: 'pendientes', t: 'Pendientes', estados: EDITABLE_EN.CONCERTACION },
  { v: 'devueltas', t: 'Devueltas', estados: ['DEVUELTA'] },
  { v: 'aprobadas', t: 'Contratadas', estados: ['CONTRATO_ASIGNADO', 'EN_EVALUACION', 'EVALUADA'] },
];
const FILTRO_VACIO = { codigo: '', desde: '', hasta: '' };

// Columnas de la tabla con ancho FIJO (px). Con table-layout: fixed el ancho de cada columna sale
// de aquí y no del contenido: la tabla mide lo mismo con muchas filas, pocas o ninguna, y en
// cualquier pestaña. Anchos tomados de lo que hoy necesita cada columna (medido en el navegador);
// el texto que no quepa se recorta con «…» y se ve completo al pasar el mouse.
const COLUMNAS = [
  { t: 'Código NT', w: 128 },
  { t: 'Prestador', w: 190 },
  { t: 'Enviada', w: 92 },
  { t: 'Período', w: 76 },
  { t: 'Modalidad', w: 96 },
  { t: 'Régimen', w: 78, cls: 'text-center' },
  { t: 'Pob.', w: 64, cls: 'text-center' },
  { t: 'N.º Contrato', w: 125 },
  { t: 'Fecha inicio', w: 100 },
  { t: 'Fecha fin', w: 92 },
  { t: 'Costo Total', w: 112, cls: 'text-end' },
  { t: 'Estado', w: 158 },   // la etapa del ciclo queda oculta (se ve al pasar el mouse)
  { t: 'Acciones', w: 258 },   // cabe [Revisar][Devolver][Asignar contrato] o [Revisar][Enviar a evaluación]
];
const ANCHO_TABLA = COLUMNAS.reduce((s, c) => s + c.w, 0);   // 1569 px

/**
 * Módulo Concertación — BANDEJA DE ENTRADA (inbox).
 * Llegan las NT enviadas desde Notas Técnicas RCV. Permite buscar por código de NT,
 * filtrar por fecha de envío y por estado (pestañas con contador), revisar la NT,
 * DEVOLVERLA con observaciones o ASIGNAR CONTRATO (aprobar).
 */
export default function ListaConcertacion() {
  const navigate = useNavigate();
  const { puede } = useAuth();
  const [todas, setTodas] = useState([]);       // NT de la bandeja (todos los estados) con los filtros
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');
  const [aviso, setAviso] = useState('');       // confirmación de la última acción
  const [f, setF] = useState(FILTRO_VACIO);
  const [codigoDeb, setCodigoDeb] = useState('');
  const [pestana, setPestana] = useState('todos');
  const [modal, setModal] = useState(null);   // { tipo: 'devolver'|'contrato', nt }

  // Búsqueda por código con espera (no consulta en cada tecla)
  useEffect(() => { const t = setTimeout(() => setCodigoDeb(f.codigo.trim()), 300); return () => clearTimeout(t); }, [f.codigo]);

  // Se traen TODOS los estados con los filtros de código y fechas; las pestañas
  // filtran en pantalla para poder mostrar el contador de cada una.
  const cargar = useCallback(() => {
    setCargando(true); setMsg('');
    const params = { estado: 'todos' };
    if (codigoDeb) params.codigo = codigoDeb;
    if (f.desde) params.desde = f.desde;
    if (f.hasta) params.hasta = f.hasta;
    listarConcertacion(params).then(r => r.success && setTodas(r.data))
      .catch(e => setMsg(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [codigoDeb, f.desde, f.hasta]);
  useEffect(() => { cargar(); }, [cargar]);

  const conteo = (p) => (p.estados ? todas.filter(n => p.estados.includes(n.estado)).length : todas.length);
  const actual = PESTANAS.find(p => p.v === pestana);
  const notas = actual.estados ? todas.filter(n => actual.estados.includes(n.estado)) : todas;
  const hayFiltros = f.codigo || f.desde || f.hasta;

  // Tras devolver / asignar contrato / enviar a evaluación: aviso en la página (en vez de una ventana emergente)
  function hecho(m) { setModal(null); setAviso(m); cargar(); }

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que dejan pestañas y filtros
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-inbox me-2 text-secondary"></i>Concertación — Bandeja de entrada</h5>
        {/* Total de filas mostradas (pestaña activa + filtros de código y fechas) */}
        <TotalFilas total={notas.length} />
      </div>

      {msg && <div className="alert alert-warning py-2"><i className="fas fa-triangle-exclamation me-2"></i>{msg}</div>}
      {aviso && (
        <div className="alert alert-success py-2 d-flex align-items-center">
          <i className="fas fa-circle-check me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}

      {/* Pestañas de estado con contador */}
      <ul className="nav nav-tabs mb-2">
        {PESTANAS.map(p => (
          <li className="nav-item" key={p.v}>
            <button className={`nav-link${pestana === p.v ? ' active' : ''}`} onClick={() => setPestana(p.v)}>
              {p.t} <span className="badge bg-secondary ms-1">{conteo(p)}</span>
            </button>
          </li>))}
      </ul>

      {/* Filtros en UNA fila (como "Notas Técnicas RCV"): [Código NT] [Enviada desde] [hasta] [Limpiar] */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        <input type="text" className="form-control form-control-sm" style={{ width: 230 }}
               placeholder="🔍 Buscar código de NT…" value={f.codigo}
               onChange={e => setF({ ...f, codigo: e.target.value })} aria-label="Código NT" />
        <div className="input-group input-group-sm" style={{ width: 235 }}>
          <span className="input-group-text">Enviada desde</span>
          <input type="date" className="form-control" value={f.desde} max={f.hasta || undefined}
                 onChange={e => setF({ ...f, desde: e.target.value })} aria-label="Enviada desde" />
        </div>
        <div className="input-group input-group-sm" style={{ width: 195 }}>
          <span className="input-group-text">hasta</span>
          <input type="date" className="form-control" value={f.hasta} min={f.desde || undefined}
                 onChange={e => setF({ ...f, hasta: e.target.value })} aria-label="Enviada hasta" />
        </div>
        {hayFiltros && (
          <button className="btn btn-sm btn-outline-secondary" onClick={() => setF(FILTRO_VACIO)}>
            <i className="fas fa-eraser me-1"></i>Limpiar</button>)}
        {cargando && <span className="small text-muted"><span className="spinner-border spinner-border-sm me-1"></span>Buscando…</span>}
      </div>

      {/* Contenedor con scroll horizontal y vertical: la tabla nunca se encoge ni se ensancha por su contenido.
          Ancho = suma de las columnas (mínimo); en pantallas más anchas ocupa el 100 % del contenedor.
          Alto FIJO (clase reutilizable tabla-scroll, el mismo en todas las tablas): igual con 0, 2 o muchas
          filas; el encabezado queda fijo al desplazar. */}
      <div className="tbl-scroll tbl-scroll-fija tabla-scroll">
        <table className="table table-hover s-tbl tabla-fija tabla-acciones-fija" style={{ width: '100%', minWidth: ANCHO_TABLA }}>
          <colgroup>{COLUMNAS.map(c => <col key={c.t} style={{ width: c.w }} />)}</colgroup>
          <thead><tr>
            {COLUMNAS.map(c => <th key={c.t} className={`celda-corta ${c.cls || ''}`} title={c.t}>{c.t}</th>)}
          </tr></thead>
          <tbody>
            {cargando && todas.length === 0 && <tr><td colSpan={COLUMNAS.length} className="text-center py-3 text-muted celda-vacia">
              <div className="vacio-visible">Cargando…</div></td></tr>}
            {!cargando && notas.length === 0 && (
              // Estado vacío: misma tabla y mismas columnas; el mensaje se centra en la parte visible
              <tr><td colSpan={COLUMNAS.length} className="text-center py-4 text-muted celda-vacia"><div className="vacio-visible">
                <i className="fas fa-inbox fa-2x d-block mb-2 opacity-25"></i>
                {todas.length > 0
                  // Hay resultados, pero en otra pestaña (los contadores indican dónde)
                  ? <>No hay notas técnicas «{actual.t}» con los filtros aplicados.</>
                  : codigoDeb ? <>Ninguna nota técnica coincide con el código «{codigoDeb}».</>
                              : 'No hay notas técnicas para el filtro seleccionado.'}
                {hayFiltros && <div className="mt-2"><button className="btn btn-sm btn-outline-secondary" onClick={() => setF(FILTRO_VACIO)}>
                  <i className="fas fa-eraser me-1"></i>Limpiar filtros</button></div>}
              </div></td></tr>)}
            {notas.map(n => (
              <tr key={n.id}>
                {/* Textos largos: «celda-corta» los recorta con «…» y «title» muestra el valor completo */}
                <td className="celda-corta" title={n.codigo_nt}><code>{n.codigo_nt}</code></td>
                <td className="celda-corta" title={n.prestador}>{n.prestador}</td>
                <td>{fecha(n.updated_at)}</td>
                <td>{n.periodo_meses ? `${n.periodo_meses} m` : '—'}</td>
                <td className="celda-corta" title={n.modalidad_pago || ''}>{n.modalidad_pago || '—'}</td>
                <td className="text-center"><Regimen valor={n.regimen} /></td>
                <td className="text-center">{(n.pob_susceptible || 0).toLocaleString('es-CO')}</td>
                <td className="celda-corta" title={n.numero_contrato || ''}>{n.numero_contrato
                  ? <span className="badge badge-corta bg-success-subtle text-success border border-success-subtle">{n.numero_contrato}</span>
                  : <span className="text-muted">Sin asignar</span>}</td>
                {/* Vigencia del contrato ("—" si aún no tiene contrato) */}
                <td>{fecha(n.fecha_inicio)}</td>
                <td>{fecha(n.fecha_fin)}</td>
                <td className="text-end celda-corta" title={fmtCOP(n.costo_total)}>{fmtCOP(n.costo_total)}</td>
                {/* Estado (la etapa del ciclo queda oculta; se ve al pasar el mouse) */}
                <td className="celda-corta"><EstadoNT estado={n.estado} /></td>
                <td>
                  {/* Acciones en una sola línea (con el tema nuevo no caben apiladas) */}
                  <div className="d-flex gap-1 flex-nowrap">
                    {/* Revisar la NT en la vista de Contrataciones (?origen=concertacion) */}
                    <button className="btn btn-xs btn-outline-secondary" title="Revisar" onClick={() => navigate(`/notas/${n.id}?origen=concertacion`)}>
                      <i className="fas fa-eye"></i></button>
                    {/* Ciclo ② → ③: la NT contratada pasa a Evaluación NT (se confirma antes) */}
                    {n.estado === 'CONTRATO_ASIGNADO' && puede('concertacion', 'editar') && (
                      <button className="btn btn-xs btn-primary" title="Pasar la NT a la etapa de Evaluación NT"
                              onClick={() => setModal({ tipo: 'evaluacion', nt: n })}>
                        <i className="fas fa-share-from-square me-1"></i>Enviar a evaluación</button>)}
                    {/* Acciones solo cuando está pendiente (en concertación) */}
                    {EDITABLE_EN.CONCERTACION.includes(n.estado) && (<>
                      <button className="btn btn-xs btn-outline-danger" title="Devolver con observaciones"
                              onClick={() => setModal({ tipo: 'devolver', nt: n })}>
                        <i className="fas fa-rotate-left me-1"></i>Devolver</button>
                      <button className="btn btn-xs btn-success" title="Asignar contrato (aprobar)"
                              onClick={() => setModal({ tipo: 'contrato', nt: n })}>
                        <i className="fas fa-file-contract me-1"></i>Asignar contrato</button>
                    </>)}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {modal?.tipo === 'devolver' && (
        <ModalDevolver nt={modal.nt} onCerrar={() => setModal(null)} onHecho={hecho} onError={setMsg} />
      )}
      {modal?.tipo === 'contrato' && (
        <ModalContrato nt={modal.nt} onCerrar={() => setModal(null)} onHecho={hecho} onError={setMsg} />
      )}
      {modal?.tipo === 'evaluacion' && (
        <ModalEnviarEvaluacion nt={modal.nt} onCerrar={() => setModal(null)} onHecho={hecho} onError={setMsg} />
      )}
    </div>
  );
}

/* Confirmación de ENVIAR A EVALUACIÓN (ciclo ② Concertación → ③ Evaluación NT) */
function ModalEnviarEvaluacion({ nt, onCerrar, onHecho, onError }) {
  const [proc, setProc] = useState(false);
  async function confirmar() {
    setProc(true);
    try {
      const r = await enviarAEvaluacion(nt.id);
      if (r.success) onHecho(`NT ${nt.codigo_nt} enviada a Evaluación NT.`);
      else onError(r.message);
    } catch (e) { onError(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }
  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 520 }} role="dialog" aria-modal="true">
        <div className="modal-sontec-head"><strong><i className="fas fa-share-from-square me-2"></i>Enviar a evaluación · {nt.codigo_nt}</strong>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button></div>
        <div className="modal-sontec-body small">
          <p className="mb-2">La NT pasará de <strong>Concertación</strong> a la etapa <strong>Evaluación NT</strong>,
            donde el rol Seguimiento evaluará su cumplimiento (programado frente a lo ejecutado en RIPS).</p>
          <div className="alert alert-warning py-2 mb-0">
            <i className="fas fa-lock me-1"></i>Desde ese momento Concertación ya no podrá modificarla.
          </div>
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-primary" disabled={proc} onClick={confirmar}>
            <i className="fas fa-share-from-square me-1"></i>{proc ? 'Enviando…' : 'Enviar a evaluación'}</button>
        </div>
      </div>
    </div>
  );
}

/* Modal de DEVOLUCIÓN con observaciones obligatorias */
function ModalDevolver({ nt, onCerrar, onHecho, onError }) {
  const [obs, setObs] = useState('');
  const [proc, setProc] = useState(false);
  async function confirmar() {
    if (!obs.trim()) { onError('Las observaciones son obligatorias.'); return; }
    setProc(true);
    try {
      const r = await devolverNota(nt.id, obs.trim());
      if (r.success) onHecho(`NT ${nt.codigo_nt} devuelta a Notas Técnicas.`);
      else onError(r.message);
    } catch (e) { onError(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }
  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 560 }}>
        <div className="modal-sontec-head"><strong><i className="fas fa-rotate-left me-2"></i>Devolver NT {nt.codigo_nt}</strong>
          <button className="btn-close" onClick={onCerrar}></button></div>
        <div className="modal-sontec-body">
          <p className="small text-muted mb-2">La NT volverá a <strong>Notas Técnicas RCV</strong> para su corrección.
            Indique el motivo de la devolución.</p>
          <label className="form-label-xs">Observaciones *</label>
          <textarea className="form-control form-control-sm" rows={4} value={obs}
                    onChange={e => setObs(e.target.value)} placeholder="Motivo de la devolución…" />
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-danger" disabled={proc || !obs.trim()} onClick={confirmar}>
            <i className="fas fa-rotate-left me-1"></i>Devolver</button>
        </div>
      </div>
    </div>
  );
}

/* Modal de ASIGNAR CONTRATO con resumen y confirmación */
function ModalContrato({ nt, onCerrar, onHecho, onError }) {
  const [numero, setNumero] = useState('');
  // Vigencia del contrato
  const [fInicio, setFInicio] = useState('');
  const [fFin, setFFin] = useState('');
  const [proc, setProc] = useState(false);
  // Fechas en formato AAAA-MM-DD: la comparación de texto equivale a la de fechas
  const fechasCompletas = !!fInicio && !!fFin;
  const fechasInvalidas = fechasCompletas && fFin < fInicio;
  async function confirmar() {
    if (!fechasCompletas) { onError('Indique la fecha de inicio y la fecha de fin del contrato.'); return; }
    if (fechasInvalidas) { onError('La fecha fin no puede ser anterior a la fecha inicio.'); return; }
    setProc(true);
    try {
      const r = await asignarContrato(nt.id, numero.trim() || null, fInicio, fFin);
      if (r.success) onHecho(`Contrato asignado a ${nt.codigo_nt}. Población marcada: ${r.data.poblacion_marcada} registros.`);
      else onError(r.message);
    } catch (e) { onError(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }
  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 560 }}>
        <div className="modal-sontec-head"><strong><i className="fas fa-file-contract me-2"></i>Asignar contrato · {nt.codigo_nt}</strong>
          <button className="btn-close" onClick={onCerrar}></button></div>
        <div className="modal-sontec-body">
          {/* Advertencia explícita: acción irreversible */}
          <div className="alert alert-warning py-2" style={{ fontSize: '.78rem' }}>
            <i className="fas fa-triangle-exclamation me-1"></i>
            <strong>Atención:</strong> una vez asignado el número de contrato:
            <ul className="mb-0 mt-1 ps-3">
              <li>Ya <strong>no se podrá editar</strong> la información de esta nota técnica.</li>
              <li>La población susceptible quedará <strong>asignada</strong> y
                  <strong> no podrá reasignarse</strong> a otro prestador ni a otra NT.</li>
            </ul>
          </div>
          {/* Resumen de la NT */}
          <table className="table table-sm s-tbl mb-2">
            <tbody>
              <tr><td className="text-muted">Prestador</td><td>{nt.prestador}</td></tr>
              <tr><td className="text-muted">Régimen</td><td><Regimen valor={nt.regimen} /></td></tr>
              <tr><td className="text-muted">Modalidad</td><td>{nt.modalidad_pago || '—'}</td></tr>
              <tr><td className="text-muted">Población susceptible</td><td>{(nt.pob_susceptible || 0).toLocaleString('es-CO')}</td></tr>
              <tr><td className="text-muted">Costo total</td><td>{fmtCOP(nt.costo_total)}</td></tr>
            </tbody>
          </table>
          <label className="form-label-xs">Número de contrato</label>
          <input className="form-control form-control-sm" value={numero}
                 onChange={e => setNumero(e.target.value)} placeholder="Ej. CTO-2026-001" />
          {/* Vigencia del contrato */}
          <div className="row g-2 mt-1">
            <div className="col-6">
              <label className="form-label-xs">Fecha inicio *</label>
              <input type="date" className="form-control form-control-sm" value={fInicio}
                     max={fFin || undefined} onChange={e => setFInicio(e.target.value)} />
            </div>
            <div className="col-6">
              <label className="form-label-xs">Fecha fin *</label>
              <input type="date" className={`form-control form-control-sm${fechasInvalidas ? ' is-invalid' : ''}`}
                     value={fFin} min={fInicio || undefined} onChange={e => setFFin(e.target.value)} />
              {fechasInvalidas && <div className="invalid-feedback">La fecha fin no puede ser anterior a la fecha inicio.</div>}
            </div>
          </div>
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-success" disabled={proc || !fechasCompletas || fechasInvalidas} onClick={confirmar}
                  title={!fechasCompletas ? 'Indique la vigencia del contrato' : undefined}>
            <i className="fas fa-check me-1"></i>Confirmar y asignar</button>
        </div>
      </div>
    </div>
  );
}
