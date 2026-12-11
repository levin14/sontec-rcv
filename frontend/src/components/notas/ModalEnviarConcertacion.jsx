import { useEffect, useState } from 'react';
import { resumenEnvioNT, enviarConcertacion } from '../../api/notas';
// Piezas del detalle compartidas con el modal «Contrato» de Concertación (un solo diseño)
import { EncabezadoNT, CondicionesNT, TablaPatEstadio, CostosNT } from './DetalleNT';
import { ContadorSinTarifa, AYUDA_SIN_TARIFA } from './SinTarifa';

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
            {/* ── Encabezado de la NT: código, prestador y habilitación (izquierda) · ubicación (derecha) ── */}
            <EncabezadoNT d={d} />
            {!d.puede_enviar && (
              <div className="alert alert-warning py-2 px-3" style={{ fontSize: '.8rem' }}>
                <i className="fas fa-lock me-2"></i>{d.motivo}</div>)}
            {/* ADVERTENCIA (no bloquea): ítems vigentes con valor / costo unitario 0 */}
            {d.puede_enviar && (d.servicios_sin_tarifa > 0 || d.medicamentos_sin_tarifa > 0) && (
              <div className="alert alert-warning py-2 px-3 d-flex align-items-center flex-wrap gap-2" style={{ fontSize: '.8rem' }}>
                <i className="fas fa-triangle-exclamation"></i>
                <span>La NT tiene ítems sin tarifa: suman $0 al valor de la NT. Puede enviarla; asigne las tarifas
                  en Modificar Tecnologías › Actualizar tarifas.</span>
                <ContadorSinTarifa servicios={d.servicios_sin_tarifa} medicamentos={d.medicamentos_sin_tarifa}
                                   className="" />
                <span className="visually-hidden">{AYUDA_SIN_TARIFA}</span>
              </div>)}

            {/* ── Condiciones de la NT: tres columnas (dos filas) ── */}
            <CondicionesNT d={d} />

            {/* ── Población por PATOLOGÍA × ESTADIO (protagonista): susceptible y objeto en el título ── */}
            <TablaPatEstadio pe={d.poblacion_pat_estadio} susceptible={d.pob_susceptible} objeto={d.pob_objeto} />

            {/* ── Desglose de costos (como el Resumen NT): servicios + medicamentos = total ── */}
            <CostosNT d={d} />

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
