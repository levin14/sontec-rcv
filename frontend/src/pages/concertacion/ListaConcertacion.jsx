import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarConcertacion, devolverNota, asignarContrato, enviarAEvaluacion, resumenEnvioNT } from '../../api/notas';
// Detalle de la NT (mismo diseño del modal «Enviar a concertación»)
import { EncabezadoNT, CondicionesNT, PoblacionNT, CostosNT, Dato } from '../../components/notas/DetalleNT';
import { useAuth } from '../../context/AuthContext';
import Regimen from '../../components/Regimen';
import TotalFilas from '../../components/TotalFilas';
import FiltroAnio, { ANIO_INICIAL, conAnio } from '../../components/FiltroAnio';
import EstadoNT from '../../components/ciclo/EstadoNT';
import FiltroEstadoNT from '../../components/ciclo/FiltroEstadoNT';
import { EDITABLE_EN } from '../../utils/cicloNT';
// PERIODO del contrato = DATEDIF(inicio; fin + 1; "M") (Plantilla 2027 V2), igual que el backend
import { periodoContrato } from '../../utils/calculoServicio';
// Departamento + municipio del catálogo único del sistema (el mismo de Prestadores; sin internet)
import FiltroGeo from '../../components/FiltroGeo';
import CeldaPrestador from '../../components/CeldaPrestador';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const fecha = (s) => (s ? String(s).slice(0, 10) : '—');

// El filtro por ESTADO usa la lista canónica (FiltroEstadoNT modulo="concertacion"): envía el
// estado REAL de la NT (p. ej. REVISION_PSS) al backend. Ya no hay grupos propios del módulo.
// Filtros que borra «Limpiar» (el año no: tiene su propio valor por defecto)
const FILTRO_VACIO = { codigo: '', depto: '', mun: '', estado: '' };

// Columnas de la tabla con ancho FIJO (px). Con table-layout: fixed el ancho de cada columna sale
// de aquí y no del contenido: la tabla mide lo mismo con muchas filas, pocas o ninguna, y en
// cualquier pestaña. Anchos tomados de lo que hoy necesita cada columna (medido en el navegador);
// el texto que no quepa se recorta con «…» y se ve completo al pasar el mouse.
const COLUMNAS = [
  { t: 'Código NT', w: 128 },
  { t: 'Prestador', w: 190 },
  // Ubicación del prestador de la NT, a la derecha de «Prestador»
  { t: 'Departamento', w: 118 },
  { t: 'Municipio', w: 150 },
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
  // Botones solo con ícono: el caso más largo [👁][↺][📄] ≈ 3 × 26 px + 2 separaciones + relleno de la celda.
  { t: 'Acciones', w: 110 },
];
const ANCHO_TABLA = COLUMNAS.reduce((s, c) => s + c.w, 0);   // 1689 px

/**
 * Módulo Concertación — BANDEJA DE ENTRADA (inbox).
 * Llegan las NT enviadas desde Notas Técnicas RCV. Permite filtrar por año, código de NT,
 * departamento y municipio del prestador y estado (el filtro de estado reemplaza las
 * pestañas), revisar la NT, DEVOLVERLA con observaciones o ASIGNAR CONTRATO (aprobar).
 * Todos los filtros se aplican en el backend (GET /concertacion) y se combinan entre sí.
 */
export default function ListaConcertacion() {
  const navigate = useNavigate();
  const { puede } = useAuth();
  const [notas, setNotas] = useState([]);       // NT de la bandeja con TODOS los filtros aplicados
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');
  const [aviso, setAviso] = useState('');       // confirmación de la última acción
  const [f, setF] = useState(FILTRO_VACIO);
  // Año de la NT (código NT); por defecto 2027, '' = «Todos». «Limpiar» no lo cambia.
  const [anio, setAnio] = useState(ANIO_INICIAL);
  const [codigoDeb, setCodigoDeb] = useState('');
  const [modal, setModal] = useState(null);   // { tipo: 'devolver'|'contrato', nt }

  // Búsqueda por código con espera (no consulta en cada tecla)
  useEffect(() => { const t = setTimeout(() => setCodigoDeb(f.codigo.trim()), 300); return () => clearTimeout(t); }, [f.codigo]);

  // Carga la bandeja con todos los filtros (año, código, departamento, municipio, estado);
  // se vuelve a consultar al cambiar cualquiera de ellos.
  const cargar = useCallback(() => {
    setCargando(true); setMsg('');
    // estado: valor real de la NT (vacío = todos los estados de la bandeja)
    const params = { estado: f.estado || 'todos' };
    if (codigoDeb) params.codigo = codigoDeb;
    if (f.depto) params.depto = f.depto;
    if (f.mun) params.mun = f.mun;
    listarConcertacion(conAnio(params, anio)).then(r => r.success && setNotas(r.data))
      .catch(e => setMsg(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [codigoDeb, f.depto, f.mun, f.estado, anio]);
  useEffect(() => { cargar(); }, [cargar]);

  const hayFiltros = f.codigo || f.depto || f.mun || f.estado;

  // Tras devolver / asignar contrato / enviar a evaluación: aviso en la página (en vez de una ventana emergente)
  function hecho(m) { setModal(null); setAviso(m); cargar(); }

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que deja la barra de filtros
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-inbox me-2 text-secondary"></i>Concertación — Bandeja de entrada</h5>
        {/* Total de filas mostradas (con todos los filtros aplicados) */}
        <TotalFilas total={notas.length} />
      </div>

      {msg && <div className="alert alert-warning py-2"><i className="fas fa-triangle-exclamation me-2"></i>{msg}</div>}
      {aviso && (
        <div className="alert alert-success py-2 d-flex align-items-center">
          <i className="fas fa-circle-check me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}

      {/* Filtros en UNA fila responsive (como "Notas Técnicas RCV"):
          [Año] [Código NT] [Departamento] [Municipio] [Estado] [Limpiar] */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        {/* Año de la NT (2027–2035 + Todos; por defecto 2027): recarga la bandeja */}
        <FiltroAnio valor={anio} onChange={setAnio} />
        <input type="text" className="form-control form-control-sm" style={{ width: 230 }}
               placeholder="🔍 Buscar código de NT…" value={f.codigo}
               onChange={e => setF({ ...f, codigo: e.target.value })} aria-label="Código NT" />
        {/* Departamento + Municipio (dependiente) del prestador: catálogo único del sistema */}
        <FiltroGeo depto={f.depto} mun={f.mun} onChange={(depto, mun) => setF({ ...f, depto, mun })} />
        {/* Estado: filtro único del sistema (lista canónica sin «En proyección») */}
        <FiltroEstadoNT modulo="concertacion" valor={f.estado} onChange={v => setF({ ...f, estado: v })} />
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
            {cargando && notas.length === 0 && <tr><td colSpan={COLUMNAS.length} className="text-center py-3 text-muted celda-vacia">
              <div className="vacio-visible">Cargando…</div></td></tr>}
            {!cargando && notas.length === 0 && (
              // Estado vacío: misma tabla y mismas columnas; el mensaje se centra en la parte visible
              <tr><td colSpan={COLUMNAS.length} className="text-center py-4 text-muted celda-vacia"><div className="vacio-visible">
                <i className="fas fa-inbox fa-2x d-block mb-2 opacity-25"></i>
                {codigoDeb ? <>Ninguna nota técnica coincide con el código «{codigoDeb}».</>
                           : 'No hay notas técnicas para los filtros seleccionados.'}
                {hayFiltros && <div className="mt-2"><button className="btn btn-sm btn-outline-secondary" onClick={() => setF(FILTRO_VACIO)}>
                  <i className="fas fa-eraser me-1"></i>Limpiar filtros</button></div>}
              </div></td></tr>)}
            {notas.map(n => (
              <tr key={n.id}>
                {/* Textos largos: «celda-corta» los recorta con «…» y «title» muestra el valor completo */}
                <td className="celda-corta" title={n.codigo_nt}><code>{n.codigo_nt}</code></td>
                {/* Prestador: nombre y, debajo, su código de habilitación (texto pequeño y gris) */}
                <CeldaPrestador nombre={n.prestador} codigo={n.codigo_habilitacion} className="celda-corta" />
                <td className="celda-corta" title={n.departamento || ''}>{n.departamento || '—'}</td>
                <td className="celda-corta" title={n.municipio || ''}>{n.municipio || '—'}</td>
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
                  {/* Acciones en una sola línea, solo íconos (el nombre va en el tooltip y en aria-label) */}
                  <div className="d-flex gap-1 flex-nowrap">
                    {/* Revisar la NT en la vista de Contrataciones (?origen=concertacion) */}
                    <button className="btn btn-xs btn-outline-secondary" title="Revisar" onClick={() => navigate(`/notas/${n.id}?origen=concertacion`)}>
                      <i className="fas fa-eye"></i></button>
                    {/* Ciclo ② → ③: la NT «Concertada» pasa a Evaluación NT (se confirma antes).
                        Solo con N.º Contrato: sin él, el botón queda deshabilitado (el backend también lo exige).
                        El <span> lleva el tooltip, porque un botón deshabilitado no muestra el suyo. */}
                    {n.estado === 'CONCERTADA' && puede('concertacion', 'editar') && (
                      <span title={n.numero_contrato ? 'Pasar la NT a la etapa de Evaluación NT'
                                                     : 'Primero asigne el N.º de contrato para pasarla a Evaluación'}>
                        <button className="btn btn-xs btn-primary" disabled={!n.numero_contrato} aria-label="Evaluación"
                                onClick={() => setModal({ tipo: 'evaluacion', nt: n })}>
                          <i className="fas fa-share-from-square"></i></button>
                      </span>)}
                    {/* Devolver / Contrato: solo en «Concertación» (EDITABLE_EN.CONCERTACION) */}
                    {EDITABLE_EN.CONCERTACION.includes(n.estado) && (<>
                      <button className="btn btn-xs btn-outline-danger" title="Devolver con observaciones" aria-label="Devolver"
                              onClick={() => setModal({ tipo: 'devolver', nt: n })}>
                        <i className="fas fa-rotate-left"></i></button>
                      <button className="btn btn-xs btn-success" title="Contrato: asignar número y vigencia (aprueba la NT)"
                              aria-label="Contrato" onClick={() => setModal({ tipo: 'contrato', nt: n })}>
                        <i className="fas fa-file-contract"></i></button>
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

/* Confirmación de «Evaluación» (ciclo ② Concertación → ③ Evaluación NT); requiere N.º Contrato */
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
        <div className="modal-sontec-head"><strong><i className="fas fa-share-from-square me-2"></i>Evaluación · {nt.codigo_nt}</strong>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button></div>
        <div className="modal-sontec-body small">
          <p className="mb-2">La NT (contrato <strong>{nt.numero_contrato}</strong>) pasará de <strong>Concertación</strong> a la etapa <strong>Evaluación NT</strong>,
            donde el rol Seguimiento evaluará su cumplimiento (programado frente a lo ejecutado en RIPS).</p>
          <div className="alert alert-warning py-2 mb-0">
            <i className="fas fa-lock me-1"></i>Desde ese momento Concertación ya no podrá modificarla.
          </div>
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-primary" disabled={proc || !nt.numero_contrato} onClick={confirmar}>
            <i className="fas fa-share-from-square me-1"></i>{proc ? 'Enviando…' : 'Evaluación'}</button>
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

/* Modal de ASIGNAR CONTRATO con el DETALLE de la NT y confirmación.
   El detalle (habilitación, NIT, ubicación, condiciones, población susceptible y objeto y
   costos servicios + medicamentos = total) sale de GET /api/notas/{id}/resumen-envio: los mismos
   datos y diseño del modal «Enviar a concertación». Cuenta solo lo VIGENTE (lo excluido en
   Concertación se informa aparte y no suma). */
function ModalContrato({ nt, onCerrar, onHecho, onError }) {
  const [numero, setNumero] = useState('');
  // Vigencia del contrato
  const [fInicio, setFInicio] = useState('');
  const [fFin, setFFin] = useState('');
  const [proc, setProc] = useState(false);
  const [d, setD] = useState(null);            // detalle de la NT
  const [errDetalle, setErrDetalle] = useState('');
  useEffect(() => {
    let vigente = true;                         // evita escribir el estado si el modal ya se cerró
    resumenEnvioNT(nt.id)
      .then(r => { if (vigente) { if (r.success) setD(r.data); else setErrDetalle(r.message); } })
      .catch(e => vigente && setErrDetalle(e.response?.data?.message || e.message));
    return () => { vigente = false; };
  }, [nt.id]);
  // Fechas en formato AAAA-MM-DD: la comparación de texto equivale a la de fechas
  const fechasCompletas = !!fInicio && !!fFin;
  const fechasInvalidas = fechasCompletas && fFin < fInicio;
  // Período contractual que fijará el contrato (el valor de la NT se recalcula con él al asignarlo)
  const periodo = fechasCompletas && !fechasInvalidas ? periodoContrato(fInicio, fFin) : null;
  const periodoCorto = periodo !== null && periodo < 1;
  async function confirmar() {
    if (!fechasCompletas) { onError('Indique la fecha de inicio y la fecha de fin del contrato.'); return; }
    if (fechasInvalidas) { onError('La fecha fin no puede ser anterior a la fecha inicio.'); return; }
    if (periodoCorto) { onError('La vigencia del contrato debe ser de al menos un mes completo.'); return; }
    setProc(true);
    try {
      const r = await asignarContrato(nt.id, numero.trim() || null, fInicio, fFin);
      if (r.success) onHecho(`Contrato asignado a ${nt.codigo_nt}. Período: ${r.data.periodo_meses} meses · `
        + `Valor contratado: ${fmtCOP(r.data.valor_total)}. Población marcada: ${r.data.poblacion_marcada} registros.`);
      else onError(r.message);
    } catch (e) { onError(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }
  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      {/* Modal amplio (820 px) como «Enviar a concertación»: encabezado → condiciones → población
          (susceptible y objeto) → costos → datos del contrato → advertencia */}
      <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 820 }}
           role="dialog" aria-modal="true" aria-labelledby="titulo-contrato">
        <div className="modal-sontec-head">
          <strong id="titulo-contrato"><i className="fas fa-file-contract me-2"></i>Contrato · {nt.codigo_nt}</strong>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button></div>
        <div className="modal-sontec-body">
          {errDetalle && <div className="alert alert-danger py-2" style={{ fontSize: '.8rem' }}>
            <i className="fas fa-triangle-exclamation me-2"></i>No se pudo cargar el detalle de la NT: {errDetalle}</div>}
          {!d && !errDetalle && (
            <div className="text-center text-muted py-3"><span className="spinner-border spinner-border-sm me-2"></span>
              Cargando el detalle de la NT…</div>)}

          {d && (<>
            {/* Prestador | NIT, código de habilitación (debajo del NIT), departamento, municipio.
                Sin el código NT: ya está en el título del modal. */}
            <EncabezadoNT d={d} habilitacionDerecha sinCodigo />
            {/* Régimen, modalidad, período, zona, servicios y medicamentos vigentes (+ excluidos) y,
                además, fecha de envío y estado actual (sin «Fase» ni el título «Condiciones de la NT») */}
            <CondicionesNT d={d} sinTitulo extra={<>
              <Dato e="Enviada" v={fecha(nt.updated_at)} col ancho={95} />
              <Dato e="Estado" v={<EstadoNT estado={nt.estado} />} title="" col ancho={95} />
            </>} />
            {/* Población: solo susceptible y objeto (sin la tabla por patología × estadio) */}
            <PoblacionNT d={d} />
            {/* Servicios + medicamentos = valor del contrato (solo lo vigente) */}
            <CostosNT d={d} etiquetaTotal="Total a contratar" />
          </>)}

          {/* Datos del contrato: número y vigencia en una sola fila, ENCIMA de la advertencia */}
          <div className="row g-2 mt-2">
            <div className="col-md-4">
              <label className="form-label-xs">Número de contrato</label>
              <input className="form-control form-control-sm" value={numero}
                     onChange={e => setNumero(e.target.value)} placeholder="Ej. 2027000001114" />
            </div>
            <div className="col-md-4">
              <label className="form-label-xs">Fecha inicio *</label>
              <input type="date" className="form-control form-control-sm" value={fInicio}
                     max={fFin || undefined} onChange={e => setFInicio(e.target.value)} />
            </div>
            <div className="col-md-4">
              <label className="form-label-xs">Fecha fin *</label>
              <input type="date" className={`form-control form-control-sm${fechasInvalidas ? ' is-invalid' : ''}`}
                     value={fFin} min={fInicio || undefined} onChange={e => setFFin(e.target.value)} />
              {fechasInvalidas && <div className="invalid-feedback">La fecha fin no puede ser anterior a la fecha inicio.</div>}
            </div>
          </div>
          {/* Período contractual (V2: DATEDIF(inicio; fin + 1; "M")): con él se recalcula el valor contratado */}
          {periodo !== null && (
            <div className={`alert ${periodoCorto ? 'alert-danger' : 'alert-info'} py-2 mt-2 mb-0`} style={{ fontSize: '.78rem' }}>
              <i className={`fas ${periodoCorto ? 'fa-triangle-exclamation' : 'fa-calendar-days'} me-1`}></i>
              {periodoCorto
                ? 'La vigencia debe ser de al menos un mes completo (período contractual = 0 meses).'
                : <>Período contractual: <strong>{periodo} {periodo === 1 ? 'mes' : 'meses'}</strong>
                    {d?.periodo_meses && Number(d.periodo_meses) !== periodo
                      ? <> (la NT está calculada a {d.periodo_meses} meses: el valor contratado se recalculará con {periodo})</>
                      : null}.</>}
            </div>)}
          {/* Advertencia explícita: acción irreversible (debajo de los datos del contrato) */}
          <div className="alert alert-warning py-2 mt-3 mb-0" style={{ fontSize: '.78rem' }}>
            <i className="fas fa-triangle-exclamation me-1"></i>
            <strong>Atención:</strong> una vez asignado el número de contrato:
            <ul className="mb-0 mt-1 ps-3">
              <li>Ya <strong>no se podrá editar</strong> la información de esta nota técnica.</li>
              <li>La población susceptible quedará <strong>asignada</strong> y
                  <strong> no podrá reasignarse</strong> a otro prestador ni a otra NT.</li>
            </ul>
          </div>
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-success" disabled={proc || !fechasCompletas || fechasInvalidas || periodoCorto} onClick={confirmar}
                  title={!fechasCompletas ? 'Indique la vigencia del contrato' : undefined}>
            <i className="fas fa-check me-1"></i>Confirmar y asignar</button>
        </div>
      </div>
    </div>
  );
}
