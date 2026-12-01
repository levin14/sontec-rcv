import { useEffect, useState } from 'react';
import { resumenEnvioNT, enviarConcertacion } from '../../api/notas';
import { regimenCorto } from '../../utils/regimen';

const cop = (n) => '$' + Math.round(Number(n) || 0).toLocaleString('es-CO');
const num = (n) => Number(n || 0).toLocaleString('es-CO');

/**
 * Modal de confirmación «Enviar a concertación» (Notas Técnicas RCV). Reemplaza el confirm nativo
 * del navegador («localhost dice…»): muestra el DETALLE de la NT que se va a enviar y pide confirmar.
 *
 * El detalle sale de GET /api/notas/{id}/resumen-envio, que también indica si el ciclo de vida
 * permite el envío (si no, el botón de confirmar queda deshabilitado y se explica el motivo).
 * Al confirmar: POST /enviar-concertacion → el backend vuelve a validar el estado, pasa la NT a
 * «Concertación» (queda bloqueada para edición) y registra la auditoría.
 *
 * Props: nota (fila del listado: id y codigo_nt) · onCerrar() · onEnviada(respuesta)
 */
export default function ModalEnviarConcertacion({ nota, onCerrar, onEnviada }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    let vigente = true;
    resumenEnvioNT(nota.id)
      .then(r => { if (vigente) { if (r.success) setD(r.data); else setError(r.message); } })
      .catch(e => vigente && setError(e.response?.data?.message || e.message));
    return () => { vigente = false; };
  }, [nota.id]);

  async function confirmar() {
    setEnviando(true); setError('');
    try {
      const r = await enviarConcertacion(nota.id);
      if (r.success) onEnviada(r);
      else setError(r.message);
    } catch (e) { setError(e.response?.data?.message || e.message); }
    finally { setEnviando(false); }
  }

  return (
    // No se cierra al hacer clic afuera (es una confirmación); sí con Cancelar o la ✕.
    // DISEÑO: encabezado de la NT (código, prestador y habilitación · NIT, departamento y municipio) →
    // Condiciones de la NT (tres columnas) → POBLACIÓN POR PATOLOGÍA × ESTADIO (protagonista) → costos.
    // Colores de la marca SONTEC (--principal, --principal-texto, --principal-suave). Modal amplio (820 px).
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 820 }} role="dialog" aria-modal="true"
           aria-labelledby="titulo-enviar-concertacion">
        <div className="modal-sontec-head">
          <strong id="titulo-enviar-concertacion"><i className="fas fa-paper-plane me-2"></i>Enviar a concertación</strong>
          <button className="btn-close" onClick={onCerrar} disabled={enviando} aria-label="Cerrar"></button>
        </div>

        <div className="modal-sontec-body">
          {error && <div className="alert alert-danger py-2"><i className="fas fa-triangle-exclamation me-2"></i>{error}</div>}
          {!d && !error && (
            <div className="text-center text-muted py-4"><span className="spinner-border spinner-border-sm me-2"></span>
              Cargando el detalle de la NT…</div>)}

          {d && (<>
            {/* ── Encabezado de la NT: código, prestador y habilitación (izquierda) · ubicación (derecha) ──
                (Se quitó «Cambio de estado»; la tarjeta «Prestador y ubicación» pasó a este lugar.) */}
            <div className="d-flex flex-wrap align-items-center gap-3 rounded px-3 py-2 mb-3"
                 style={{ background: 'var(--principal-suave)', borderLeft: '4px solid var(--principal)' }}>
              <div style={{ minWidth: 0, flex: '1 1 260px' }}>
                <div className="text-uppercase text-muted" style={{ fontSize: '.65rem', letterSpacing: '.04em' }}>Código NT</div>
                <div className="fw-bold" style={{ fontSize: '1.15rem', color: 'var(--principal-texto)', fontFamily: 'var(--bs-font-monospace)' }}>
                  {d.codigo_nt}</div>
                <div className="text-truncate" style={{ fontSize: '.8rem' }} title={d.prestador || undefined}>
                  {d.prestador || '—'} <span className="text-muted">· {d.codigo_habilitacion || '—'}</span></div>
              </div>
              {/* Ubicación del prestador (sin título: se entiende junto al prestador) */}
              <div className="ps-md-3" style={{ flex: '0 1 300px', borderLeft: '1px solid var(--principal-linea)' }}>
                <dl className="mb-0" style={{ fontSize: '.8rem', lineHeight: 1.5 }}>
                  <Dato e="NIT" v={d.nit} ancho={95} />
                  <Dato e="Departamento" v={d.departamento} ancho={95} />
                  <Dato e="Municipio" v={d.municipio} ancho={95} />
                </dl>
              </div>
            </div>
            {!d.puede_enviar && (
              <div className="alert alert-warning py-2 px-3" style={{ fontSize: '.8rem' }}>
                <i className="fas fa-lock me-2"></i>{d.motivo}</div>)}

            {/* (Se quitaron los indicadores «Población total» y «Costo total NT») */}
            {/* ── Condiciones de la NT: tres columnas (dos filas) ── */}
            <Tarjeta icono="fa-file-medical" titulo="Condiciones de la NT">
              <Dato e="Régimen" v={regimenCorto(d.regimen)} title={d.regimen || undefined} col ancho={95} />
              <Dato e="Modalidad" v={d.modalidad_pago} col ancho={95} />
              <Dato e="Período" v={d.periodo_meses ? `${d.periodo_meses} meses` : ''} col ancho={95} />
              <Dato e="Zona" v={d.zona} col ancho={95} />
              <Dato e="Servicios" v={num(d.servicios)} col ancho={95} />
              <Dato e="Medicamentos" v={num(d.medicamentos)} col ancho={95} />
            </Tarjeta>

            {/* ── Población por PATOLOGÍA × ESTADIO (protagonista): susceptible y objeto en el título ── */}
            <TablaPatEstadio pe={d.poblacion_pat_estadio} susceptible={d.pob_susceptible} objeto={d.pob_objeto} />

            {/* ── Desglose de costos (como el Resumen NT): servicios + medicamentos = total ── */}
            <div className="d-flex flex-wrap align-items-center gap-3 border rounded px-3 py-2 mt-3" style={{ fontSize: '.82rem' }}>
              <span className="text-uppercase text-secondary fw-semibold" style={{ fontSize: '.68rem', letterSpacing: '.04em' }}>
                <i className="fas fa-calculator me-1" style={{ color: 'var(--principal)' }}></i>Costos</span>
              <span>Servicios <strong className="tabular">{cop(d.valor_total_servicios)}</strong></span>
              <span className="text-muted">+</span>
              <span>Medicamentos <strong className="tabular">{cop(d.valor_total_medicamentos)}</strong></span>
              <span className="text-muted">=</span>
              <span className="ms-md-auto">Total <strong className="tabular" style={{ color: 'var(--principal-texto)' }}>{cop(d.valor_total)}</strong></span>
            </div>

            <div className="d-flex align-items-start gap-2 mt-3 text-muted" style={{ fontSize: '.75rem' }}>
              <i className="fas fa-circle-info mt-1"></i>
              <span>Al confirmar, la NT pasa a <strong>Concertación</strong> y queda <strong>bloqueada para edición</strong> en
                Notas Técnicas RCV (solo Concertación podrá devolverla). El envío queda registrado en la auditoría.</span>
            </div>
          </>)}
        </div>

        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar} disabled={enviando}>Cancelar</button>
          <button className="btn btn-sm btn-success fw-bold" onClick={confirmar}
                  disabled={!d || !d.puede_enviar || enviando}>
            {enviando ? <><span className="spinner-border spinner-border-sm me-1"></span>Enviando…</>
                      : <><i className="fas fa-paper-plane me-1"></i>Confirmar envío a concertación</>}
          </button>
        </div>
      </div>
    </div>
  );
}

// Color por patología (mismo criterio en todo SONTEC: identidad, no estado)
const COLOR_PAT = { DM: '#2980b9', HTA: '#c0392b', MIXTO: '#8e44ad' };

/**
 * Población de la NT por PATOLOGÍA (DM, HTA, MIXTO) × ESTADIO de ERC (1, 2, 3A, 3B, 4, 5, SIN ESTADIO),
 * con totales por fila y columna. En el título: población susceptible y objeto.
 * pe: { patologias, estadios, conteos: {pat: {est: n}}, total_patologia, total_estadio, total }
 */
function TablaPatEstadio({ pe, susceptible, objeto }) {
  if (!pe) return null;
  const celda = (n) => (n ? num(n) : <span className="text-muted opacity-50">0</span>);
  return (
    <div className="border rounded mt-3">
      <div className="d-flex flex-wrap align-items-center gap-2 px-3 py-1 border-bottom"
           style={{ background: 'var(--superficie, #f8f9fa)' }}>
        <span className="fw-semibold text-uppercase text-secondary" style={{ fontSize: '.68rem', letterSpacing: '.04em' }}>
          <i className="fas fa-users me-1" style={{ color: 'var(--principal)' }}></i>Población por patología y estadio</span>
        <span className="ms-auto d-flex gap-3" style={{ fontSize: '.75rem' }}>
          <span>Susceptible <strong className="tabular" style={{ color: 'var(--principal-texto)' }}>{num(susceptible)}</strong></span>
          <span>Objeto <strong className="tabular">{num(objeto)}</strong></span>
        </span>
      </div>
      <div className="table-responsive">
        <table className="table table-sm mb-0 text-center align-middle" style={{ fontSize: '.78rem' }}>
          <thead>
            <tr className="text-muted" style={{ fontSize: '.7rem' }}>
              <th className="text-start ps-3 fw-semibold">Patología</th>
              {pe.estadios.map(e => <th key={e} className="fw-semibold">{e === 'SIN ESTADIO' ? 'Sin est.' : `Est. ${e}`}</th>)}
              <th className="fw-semibold" style={{ background: 'var(--principal-suave)' }}>Total</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {pe.patologias.map(p => (
              <tr key={p}>
                <td className="text-start ps-3">
                  <span className="badge" style={{ background: COLOR_PAT[p] || '#6c757d' }}>{p}</span></td>
                {pe.estadios.map(e => <td key={e}>{celda(pe.conteos[p]?.[e])}</td>)}
                <td className="fw-bold" style={{ background: 'var(--principal-suave)' }}>{num(pe.total_patologia[p])}</td>
              </tr>))}
          </tbody>
          <tfoot className="tabular">
            <tr className="fw-bold" style={{ borderTop: '2px solid var(--principal-linea)' }}>
              <td className="text-start ps-3">Total</td>
              {pe.estadios.map(e => <td key={e}>{num(pe.total_estadio[e])}</td>)}
              <td style={{ background: 'var(--principal-suave)', color: 'var(--principal-texto)' }}>{num(pe.total)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}

/** Tarjeta de detalle: título con ícono y filas «etiqueta | valor» alineadas. */
// Ancho completo; los datos van en TRES columnas (una en móvil) con row-cols de Bootstrap.
function Tarjeta({ icono, titulo, children }) {
  return (
    <div className="border rounded">
      <div className="px-3 py-1 fw-semibold text-uppercase text-secondary border-bottom"
           style={{ fontSize: '.68rem', letterSpacing: '.04em', background: 'var(--superficie, #f8f9fa)' }}>
        <i className={`fas ${icono} me-1`} style={{ color: 'var(--principal)' }}></i>{titulo}</div>
      <dl className="row row-cols-1 row-cols-md-3 g-0 mb-0 px-3 py-2" style={{ fontSize: '.8rem', lineHeight: 1.6 }}>
        {children}</dl>
    </div>
  );
}

/** Fila «etiqueta | valor»: etiqueta de ancho fijo y valor alineado a la izquierda (recorta con «…»).
 *  col: la fila es una columna de la cuadrícula de la Tarjeta · ancho: ancho de la etiqueta (px). */
function Dato({ e, v, title, col = false, ancho = 130 }) {
  const hay = v !== null && v !== undefined && String(v).trim() !== '';
  return (
    <div className={`d-flex gap-2${col ? ' col pe-3' : ''}`}>
      <dt className="text-muted fw-normal flex-shrink-0" style={{ width: ancho }}>{e}</dt>
      <dd className="mb-0 text-truncate fw-medium" title={title ?? (hay ? String(v) : undefined)}>
        {hay ? v : <span className="text-muted">—</span>}</dd>
    </div>
  );
}
