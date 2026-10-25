import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarConcertacion, devolverNota, asignarContrato } from '../../api/notas';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const fecha = (s) => (s ? String(s).slice(0, 10) : '—');

// Estados de la NT en el flujo de concertación → etiqueta + color del badge
const ESTADO_INFO = {
  REVISION_PSS: { txt: 'Enviada a concertación', cls: 'bg-warning text-dark' },
  CONCERTADA: { txt: 'En concertación', cls: 'bg-info text-dark' },
  DEVUELTA: { txt: 'Devuelta', cls: 'bg-danger' },
  CONTRATO_ASIGNADO: { txt: 'Contrato asignado', cls: 'bg-success' },
};
const FILTROS = [
  { v: 'todos', t: 'Todas' },
  { v: 'pendientes', t: 'Pendientes' },
  { v: 'devueltas', t: 'Devueltas' },
  { v: 'aprobadas', t: 'Aprobadas' },
];

/**
 * Módulo Concertación — BANDEJA DE ENTRADA (inbox).
 * Llegan las NT enviadas desde Notas Técnicas RCV. Permite filtrar por estado y
 * fechas, revisar la NT, DEVOLVERLA con observaciones o ASIGNAR CONTRATO (aprobar).
 */
export default function ListaConcertacion() {
  const navigate = useNavigate();
  const [notas, setNotas] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');
  const [f, setF] = useState({ estado: 'todos', desde: '', hasta: '' });
  const [modal, setModal] = useState(null);   // { tipo: 'devolver'|'contrato', nt }

  const cargar = useCallback(() => {
    setCargando(true); setMsg('');
    const params = { estado: f.estado };
    if (f.desde) params.desde = f.desde;
    if (f.hasta) params.hasta = f.hasta;
    listarConcertacion(params).then(r => r.success && setNotas(r.data)).finally(() => setCargando(false));
  }, [f]);
  useEffect(() => { cargar(); }, [cargar]);

  function badge(est) {
    const i = ESTADO_INFO[est] || { txt: est, cls: 'bg-light text-dark border' };
    return <span className={`badge ${i.cls}`}>{i.txt}</span>;
  }

  return (
    <div className="card p-3">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-inbox me-2 text-secondary"></i>Concertación — Bandeja de entrada</h5>
        <span className="ms-auto small text-muted">{notas.length} NT</span>
      </div>

      {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}

      {/* Filtros: estado + rango de fechas */}
      <div className="d-flex gap-2 flex-wrap align-items-end mb-2">
        <div><label className="form-label-xs">Estado</label>
          <select className="form-select form-select-sm" value={f.estado}
                  onChange={e => setF({ ...f, estado: e.target.value })}>
            {FILTROS.map(x => <option key={x.v} value={x.v}>{x.t}</option>)}
          </select></div>
        <div><label className="form-label-xs">Desde</label>
          <input type="date" className="form-control form-control-sm" value={f.desde}
                 onChange={e => setF({ ...f, desde: e.target.value })} /></div>
        <div><label className="form-label-xs">Hasta</label>
          <input type="date" className="form-control form-control-sm" value={f.hasta}
                 onChange={e => setF({ ...f, hasta: e.target.value })} /></div>
        <button className="btn btn-xs btn-outline-secondary" onClick={() => setF({ estado: 'todos', desde: '', hasta: '' })}>Limpiar</button>
      </div>

      <div className="tbl-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 1180 }}>
          <thead><tr>
            <th>Código NT</th><th>Prestador</th><th>Enviada</th><th>Período</th><th>Modalidad</th>
            <th>Régimen</th><th>Pob.</th><th>N.º Contrato</th><th>Costo Total</th><th>Estado</th><th>Acciones</th>
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={11} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && notas.length === 0 && (
              <tr><td colSpan={11} className="text-center py-4 text-muted">
                <i className="fas fa-inbox fa-2x d-block mb-2 opacity-25"></i>
                No hay notas técnicas para el filtro seleccionado.
              </td></tr>)}
            {notas.map(n => (
              <tr key={n.id}>
                <td><code>{n.codigo_nt}</code></td>
                <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={n.prestador}>{n.prestador}</td>
                <td>{fecha(n.updated_at)}</td>
                <td>{n.periodo_meses ? `${n.periodo_meses} m` : '—'}</td>
                <td>{n.modalidad_pago || '—'}</td>
                <td>{n.regimen || '—'}</td>
                <td className="text-center">{(n.pob_susceptible || 0).toLocaleString('es-CO')}</td>
                <td>{n.numero_contrato
                  ? <span className="badge bg-success-subtle text-success border border-success-subtle">{n.numero_contrato}</span>
                  : <span className="text-muted">Sin asignar</span>}</td>
                <td className="text-end">{fmtCOP(n.costo_total)}</td>
                <td>{badge(n.estado)}</td>
                <td>
                  <div className="d-flex gap-1 flex-wrap">
                    {/* Revisar la NT (modo revisión, abre el detalle) */}
                    <button className="btn btn-xs btn-outline-secondary" title="Revisar" onClick={() => navigate(`/notas/${n.id}`)}>
                      <i className="fas fa-eye"></i></button>
                    {/* Acciones solo cuando está pendiente (en concertación) */}
                    {['REVISION_PSS', 'CONCERTADA'].includes(n.estado) && (<>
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
        <ModalDevolver nt={modal.nt} onCerrar={() => setModal(null)}
                       onHecho={(m) => { setModal(null); alert('✅ ' + m); cargar(); }}
                       onError={setMsg} />
      )}
      {modal?.tipo === 'contrato' && (
        <ModalContrato nt={modal.nt} onCerrar={() => setModal(null)}
                       onHecho={(m) => { setModal(null); alert('✅ ' + m); cargar(); }}
                       onError={setMsg} />
      )}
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
  const [proc, setProc] = useState(false);
  async function confirmar() {
    setProc(true);
    try {
      const r = await asignarContrato(nt.id, numero.trim() || null);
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
              <tr><td className="text-muted">Régimen</td><td>{nt.regimen || '—'}</td></tr>
              <tr><td className="text-muted">Modalidad</td><td>{nt.modalidad_pago || '—'}</td></tr>
              <tr><td className="text-muted">Población susceptible</td><td>{(nt.pob_susceptible || 0).toLocaleString('es-CO')}</td></tr>
              <tr><td className="text-muted">Costo total</td><td>{fmtCOP(nt.costo_total)}</td></tr>
            </tbody>
          </table>
          <label className="form-label-xs">Número de contrato (opcional)</label>
          <input className="form-control form-control-sm" value={numero}
                 onChange={e => setNumero(e.target.value)} placeholder="Ej. CTO-2026-001" />
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-success" disabled={proc} onClick={confirmar}>
            <i className="fas fa-check me-1"></i>Confirmar y asignar</button>
        </div>
      </div>
    </div>
  );
}
