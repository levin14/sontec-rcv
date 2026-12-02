/**
 * Piezas del DETALLE de una NT para los modales de confirmación del ciclo de vida:
 *   · «Enviar a concertación» (Notas Técnicas RCV)  → ModalEnviarConcertacion
 *   · «Contrato» (Concertación — Bandeja de entrada) → ModalContrato
 * Todas reciben el objeto `d` de GET /api/notas/{id}/resumen-envio. Un solo diseño para ambos
 * modales (colores de la marca SONTEC: --principal, --principal-texto, --principal-suave).
 */
import { regimenCorto } from '../../utils/regimen';

export const cop = (n) => '$' + Math.round(Number(n) || 0).toLocaleString('es-CO');
export const num = (n) => Number(n || 0).toLocaleString('es-CO');

/** Encabezado: código NT, prestador y habilitación (izquierda) · NIT, departamento y municipio (derecha).
 *  habilitacionDerecha: el código de habilitación va DEBAJO del NIT (y no junto al prestador, para no
 *  repetirlo). Lo usa el modal «Contrato».
 *  sinCodigo: no muestra el código NT (cuando ya está en el título del modal, p. ej. «Contrato · NT-…»);
 *  la columna izquierda queda solo con el prestador, con su etiqueta. */
export function EncabezadoNT({ d, habilitacionDerecha = false, sinCodigo = false }) {
  return (
    <div className="d-flex flex-wrap align-items-center gap-3 rounded px-3 py-2 mb-3"
         style={{ background: 'var(--principal-suave)', borderLeft: '4px solid var(--principal)' }}>
      <div style={{ minWidth: 0, flex: '1 1 260px' }}>
        <div className="text-uppercase text-muted" style={{ fontSize: '.65rem', letterSpacing: '.04em' }}>
          {sinCodigo ? 'Prestador' : 'Código NT'}</div>
        {!sinCodigo && (
          <div className="fw-bold" style={{ fontSize: '1.15rem', color: 'var(--principal-texto)', fontFamily: 'var(--bs-font-monospace)' }}>
            {d.codigo_nt}</div>)}
        {/* Con sinCodigo el nombre del prestador hace SALTO DE LÍNEA (se lee completo, sin «…»);
            si no, se recorta en una sola línea y se ve completo al pasar el mouse. */}
        <div className={sinCodigo ? 'fw-semibold text-break' : 'text-truncate'}
             style={{ fontSize: sinCodigo ? '.9rem' : '.8rem', lineHeight: sinCodigo ? 1.3 : undefined }}
             title={d.prestador || undefined}>
          {d.prestador || '—'}
          {!habilitacionDerecha && <span className="text-muted"> · {d.codigo_habilitacion || '—'}</span>}</div>
      </div>
      {/* Ubicación del prestador (sin título: se entiende junto al prestador) */}
      <div className="ps-md-3" style={{ flex: '0 1 300px', borderLeft: '1px solid var(--principal-linea)' }}>
        <dl className="mb-0" style={{ fontSize: '.8rem', lineHeight: 1.5 }}>
          <Dato e="NIT" v={d.nit} ancho={95} />
          {habilitacionDerecha && <Dato e="Habilitación" v={d.codigo_habilitacion} ancho={95} />}
          <Dato e="Departamento" v={d.departamento} ancho={95} />
          <Dato e="Municipio" v={d.municipio} ancho={95} />
        </dl>
      </div>
    </div>
  );
}

/** Condiciones de la NT en tres columnas. `extra`: datos adicionales al final (p. ej. fecha de envío).
 *  sinTitulo: oculta la franja «Condiciones de la NT» (modal «Contrato»). */
export function CondicionesNT({ d, extra = null, sinTitulo = false }) {
  // En Concertación los excluidos NO suman: se informan al lado del conteo vigente
  const conExcluidos = (n, x) => (x ? <>{num(n)} <span className="text-muted fw-normal">(+{num(x)} excluido{x === 1 ? '' : 's'})</span></> : num(n));
  return (
    <Tarjeta icono="fa-file-medical" titulo={sinTitulo ? null : 'Condiciones de la NT'}>
      <Dato e="Régimen" v={regimenCorto(d.regimen)} title={d.regimen || undefined} col ancho={95} />
      <Dato e="Modalidad" v={d.modalidad_pago} col ancho={95} />
      <Dato e="Período" v={d.periodo_meses ? `${d.periodo_meses} meses` : ''} col ancho={95} />
      <Dato e="Zona" v={d.zona} col ancho={95} />
      <Dato e="Servicios" v={conExcluidos(d.servicios, d.servicios_excluidos)} title={String(d.servicios)} col ancho={95} />
      <Dato e="Medicamentos" v={conExcluidos(d.medicamentos, d.medicamentos_excluidos)} title={String(d.medicamentos)} col ancho={95} />
      {extra}
    </Tarjeta>
  );
}

/** Desglose de costos (como el Resumen NT): servicios + medicamentos = total. */
export function CostosNT({ d, etiquetaTotal = 'Total' }) {
  return (
    <div className="d-flex flex-wrap align-items-center gap-3 border rounded px-3 py-2 mt-3" style={{ fontSize: '.82rem' }}>
      <span className="text-uppercase text-secondary fw-semibold" style={{ fontSize: '.68rem', letterSpacing: '.04em' }}>
        <i className="fas fa-calculator me-1" style={{ color: 'var(--principal)' }}></i>Costos</span>
      <span>Servicios <strong className="tabular">{cop(d.valor_total_servicios)}</strong></span>
      <span className="text-muted">+</span>
      <span>Medicamentos <strong className="tabular">{cop(d.valor_total_medicamentos)}</strong></span>
      <span className="text-muted">=</span>
      <span className="ms-md-auto">{etiquetaTotal} <strong className="tabular" style={{ color: 'var(--principal-texto)' }}>{cop(d.valor_total)}</strong></span>
    </div>
  );
}

/** Franja compacta de población (susceptible y objeto), con el mismo estilo que la de costos.
 *  La usa el modal «Contrato» en lugar de la tabla por patología × estadio. */
export function PoblacionNT({ d }) {
  return (
    <div className="d-flex flex-wrap align-items-center gap-3 border rounded px-3 py-2 mt-3" style={{ fontSize: '.82rem' }}>
      <span className="text-uppercase text-secondary fw-semibold" style={{ fontSize: '.68rem', letterSpacing: '.04em' }}>
        <i className="fas fa-users me-1" style={{ color: 'var(--principal)' }}></i>Población</span>
      <span>Susceptible <strong className="tabular" style={{ color: 'var(--principal-texto)' }}>{num(d.pob_susceptible)}</strong></span>
      <span>Objeto <strong className="tabular">{num(d.pob_objeto)}</strong></span>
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
export function TablaPatEstadio({ pe, susceptible, objeto }) {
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
export function Tarjeta({ icono, titulo, children }) {
  return (
    <div className="border rounded">
      {/* Sin título (titulo vacío) la tarjeta muestra solo los datos, sin la franja superior */}
      {titulo && (
        <div className="px-3 py-1 fw-semibold text-uppercase text-secondary border-bottom"
             style={{ fontSize: '.68rem', letterSpacing: '.04em', background: 'var(--superficie, #f8f9fa)' }}>
          <i className={`fas ${icono} me-1`} style={{ color: 'var(--principal)' }}></i>{titulo}</div>)}
      <dl className="row row-cols-1 row-cols-md-3 g-0 mb-0 px-3 py-2" style={{ fontSize: '.8rem', lineHeight: 1.6 }}>
        {children}</dl>
    </div>
  );
}

/** Fila «etiqueta | valor»: etiqueta de ancho fijo y valor alineado a la izquierda (recorta con «…»).
 *  col: la fila es una columna de la cuadrícula de la Tarjeta · ancho: ancho de la etiqueta (px). */
export function Dato({ e, v, title, col = false, ancho = 130 }) {
  const hay = v !== null && v !== undefined && (typeof v !== 'string' || v.trim() !== '');
  return (
    <div className={`d-flex gap-2${col ? ' col pe-3' : ''}`}>
      <dt className="text-muted fw-normal flex-shrink-0" style={{ width: ancho }}>{e}</dt>
      <dd className="mb-0 text-truncate fw-medium" title={title ?? (hay && typeof v !== 'object' ? String(v) : undefined)}>
        {hay ? v : <span className="text-muted">—</span>}</dd>
    </div>
  );
}
