import { useEffect, useState } from 'react';
import { getDevoluciones } from '../../api/notas';

// Fecha y hora legibles: "21/11/2026 14:06"
const fmtFechaHora = (s) => {
  if (!s) return '—';
  const d = new Date(s);
  return isNaN(d) ? String(s) : d.toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
};

/**
 * Observaciones de DEVOLUCIÓN de una NT (solo lectura), para el módulo Notas Técnicas RCV.
 * Muestra el historial completo que registró Concertación al devolver la NT: texto de la
 * observación, quién la registró y cuándo (la más reciente primero, resaltada).
 * Fuente: GET /api/notas/{id}/devoluciones (bitácora nt_concertacion).
 * Solo se cierra con «Cerrar», la X o Esc (no al hacer clic fuera), como los demás modales.
 */
export default function ModalDevoluciones({ nota, onCerrar }) {
  const [lista, setLista] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    getDevoluciones(nota.id)
      .then(r => r.success ? setLista(r.data) : setError(r.message))
      .catch(e => setError(e.response?.data?.message || e.message));
  }, [nota.id]);

  // Cerrar con la tecla Esc
  useEffect(() => {
    const alPulsar = (e) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', alPulsar);
    return () => document.removeEventListener('keydown', alPulsar);
  }, [onCerrar]);

  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 620 }} role="dialog" aria-modal="true" aria-labelledby="dev-titulo">
        <div className="modal-sontec-head">
          <div>
            <strong id="dev-titulo"><i className="fas fa-comment-dots me-2"></i>Observaciones de devolución</strong>
            <div className="small text-muted mt-1">
              NT <code>{nota.codigo_nt}</code>
              {lista && <> · {lista.length} {lista.length === 1 ? 'devolución' : 'devoluciones'}</>}
            </div>
          </div>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button>
        </div>

        <div className="modal-sontec-body" style={{ maxHeight: '60vh', overflowY: 'auto' }}>
          {error && <div className="alert alert-warning py-2 mb-0">{error}</div>}
          {!error && !lista && <div className="text-muted small"><span className="spinner-border spinner-border-sm me-1"></span>Cargando…</div>}
          {lista && lista.length === 0 && <div className="text-muted small">Esta NT no tiene observaciones de devolución.</div>}
          {lista && lista.length > 0 && (
            <ol className="dev-lista">
              {lista.map((d, i) => (
                <li key={d.id} className={`dev-item${i === 0 ? ' dev-item-ultima' : ''}`}>
                  <div className="dev-meta">
                    {i === 0 && <span className="badge bg-danger-subtle text-danger border border-danger-subtle me-2">Más reciente</span>}
                    <span><i className="far fa-user me-1"></i>{d.usuario || 'Usuario desconocido'}</span>
                    <span className="ms-auto"><i className="far fa-clock me-1"></i>{fmtFechaHora(d.fecha)}</span>
                  </div>
                  {/* Texto tal como se escribió (respeta saltos de línea) */}
                  <div className="dev-texto">{d.observacion || <span className="text-muted">(sin texto)</span>}</div>
                </li>
              ))}
            </ol>
          )}
        </div>

        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </div>
  );
}
