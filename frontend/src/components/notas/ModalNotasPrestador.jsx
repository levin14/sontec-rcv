import { useState, useEffect, useCallback } from 'react';
import { notasDePrestador } from '../../api/notas';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const fecha = (s) => (s ? String(s).slice(0, 10) : '—');

/**
 * Modal con las notas técnicas de un prestador.
 *  - Por defecto muestra las VIGENTES (cobertura activa: periodo_fin >= hoy).
 *  - Permite filtrar por AÑO (histórico). Los años salen dinámicamente del backend.
 *  - Estado vacío amigable cuando no hay NT para el filtro.
 */
export default function ModalNotasPrestador({ prestador, onCerrar }) {
  const [anio, setAnio] = useState(null);       // null = vigentes
  const [data, setData] = useState({ notas: [], anios: [], criterio_vigencia: '' });
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');

  const cargar = useCallback(() => {
    setCargando(true); setError('');
    notasDePrestador(prestador.id, anio)
      .then(r => { if (r.success) setData(r.data); else setError(r.message); })
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [prestador.id, anio]);
  useEffect(() => { cargar(); }, [cargar]);

  const notas = data.notas || [];

  function badgeEstado(est) {
    const e = (est || '').toUpperCase();
    const cls = e === 'EN_CREACION' ? 'bg-secondary'
      : e.includes('REVISION') ? 'bg-warning text-dark'
      : e.includes('CONCERT') ? 'bg-info text-dark'
      : e.includes('IPS') || e.includes('ENVIAD') ? 'bg-primary'
      : e === 'LIQUIDADA' ? 'bg-success' : e === 'ANULADA' ? 'bg-danger' : 'bg-light text-dark border';
    return <span className={`badge ${cls}`}>{est || '—'}</span>;
  }

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec lg" onClick={e => e.stopPropagation()} style={{ maxWidth: 940 }}>
        <div className="modal-sontec-head">
          <strong>
            <i className="fas fa-folder-open me-2"></i>
            Notas Técnicas · {prestador.razon_social} <span className="text-muted">({prestador.codigo_habilitacion})</span>
          </strong>
          <button className="btn-close" onClick={onCerrar}></button>
        </div>

        <div className="modal-sontec-body">
          {/* Control Vigentes / Histórico por año */}
          <div className="d-flex gap-2 align-items-center flex-wrap mb-2">
            <div className="btn-group btn-group-sm" role="group">
              <button className={`btn ${!anio ? 'btn-success' : 'btn-outline-success'}`}
                      onClick={() => setAnio(null)}>
                <i className="fas fa-circle-check me-1"></i>Vigentes
              </button>
              <button className={`btn ${anio ? 'btn-secondary' : 'btn-outline-secondary'}`}
                      onClick={() => setAnio(data.anios?.[0] || new Date().getFullYear())}
                      disabled={(data.anios || []).length === 0}>
                <i className="fas fa-clock-rotate-left me-1"></i>Histórico
              </button>
            </div>
            {anio && (
              <select className="form-select form-select-sm w-auto" value={anio}
                      onChange={e => setAnio(Number(e.target.value))}>
                {(data.anios || []).map(a => <option key={a} value={a}>{a}</option>)}
              </select>
            )}
            <span className="ms-auto small text-muted">{notas.length} nota(s) técnica(s)</span>
          </div>

          <div className="text-muted mb-2" style={{ fontSize: '.7rem' }}>
            <i className="fas fa-circle-info me-1"></i>{data.criterio_vigencia}
          </div>

          {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
            <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

          <div className="tbl-scroll" style={{ maxHeight: 420 }}>
            <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 880 }}>
              <thead><tr>
                <th>Código NT</th><th>Creada</th><th>Período</th><th>Modalidad</th>
                <th>Régimen</th><th>N.º Contrato</th><th>Costo Total</th><th>Estado</th><th>Vigencia</th><th>Acción</th>
              </tr></thead>
              <tbody>
                {cargando && <tr><td colSpan={10} className="text-center py-3 text-muted">Cargando…</td></tr>}
                {!cargando && notas.length === 0 && (
                  <tr><td colSpan={10} className="text-center py-4 text-muted">
                    <i className="fas fa-folder-open fa-2x d-block mb-2 opacity-25"></i>
                    {anio ? `Este prestador no tiene notas técnicas del año ${anio}.`
                          : 'Este prestador no tiene notas técnicas vigentes.'}
                  </td></tr>)}
                {notas.map(n => (
                  <tr key={n.id}>
                    <td><code>{n.codigo_nt}</code></td>
                    <td>{fecha(n.created_at)}</td>
                    <td>{fecha(n.periodo_inicio)} – {fecha(n.periodo_fin)}
                        {n.periodo_meses ? <span className="text-muted"> ({n.periodo_meses}m)</span> : null}</td>
                    <td>{n.modalidad_pago || '—'}</td>
                    <td>{n.regimen || '—'}</td>
                    <td>{n.numero_contrato
                      ? <span className="badge bg-success-subtle text-success border border-success-subtle">{n.numero_contrato}</span>
                      : <span className="text-muted">Sin asignar</span>}</td>
                    <td className="text-end">{cop(n.costo_total)}</td>
                    <td>{badgeEstado(n.estado)}</td>
                    <td>{n.vigente
                      ? <span className="badge bg-success">Vigente</span>
                      : <span className="badge bg-secondary">Vencida</span>}</td>
                    <td>
                      {/* Abre/consulta la NT en una PESTAÑA NUEVA */}
                      <button className="btn btn-xs btn-outline-primary" title="Abrir / consultar NT (pestaña nueva)"
                              onClick={() => window.open(`/notas/${n.id}`, '_blank', 'noopener')}>
                        <i className="fas fa-up-right-from-square"></i>
                      </button>
                    </td>
                  </tr>))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </div>
  );
}
