import { useState, useEffect } from 'react';
import { versionNota } from '../../api/notas';
import { regimenCorto } from '../../utils/regimen';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');

/**
 * Visor de SOLO LECTURA de una versión de la NT:
 *   tipo='enviada'    → la NT tal como se envió a concertación (snapshot).
 *   tipo='contratada' → la NT con los ajustes de concertación (estado vivo).
 * Muestra encabezado, resumen de población/costos y las tablas de servicios y
 * medicamentos de esa versión.
 */
export default function ModalVersionNT({ idNt, tipo, onCerrar }) {
  const [data, setData] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setCargando(true); setError('');
    versionNota(idNt, tipo)
      .then(r => { if (r.success) setData(r.data); else setError(r.message); })
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [idNt, tipo]);

  const esEnviada = tipo === 'enviada';
  const servicios = data?.servicios || [];
  const medicamentos = data?.medicamentos || [];

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec lg" onClick={e => e.stopPropagation()} style={{ maxWidth: 960 }}>
        <div className="modal-sontec-head" style={{ background: esEnviada ? '#eef4ff' : '#f0fff4' }}>
          <strong>
            <i className={`me-2 fas ${esEnviada ? 'fa-paper-plane' : 'fa-file-contract'}`}></i>
            {data?.codigo_nt || 'Nota Técnica'} ·{' '}
            <span className={`badge ${esEnviada ? 'bg-primary' : 'bg-success'}`}>
              {esEnviada ? 'Versión enviada' : 'Versión contratada'}
            </span>
          </strong>
          <button className="btn-close" onClick={onCerrar}></button>
        </div>

        <div className="modal-sontec-body">
          {cargando && <div className="text-center py-3 text-muted">Cargando…</div>}
          {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
            <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

          {data && !cargando && (<>
            {esEnviada && data._sin_snapshot && (
              <div className="alert alert-warning py-1 px-2" style={{ fontSize: '.75rem' }}>
                Esta NT aún no tiene snapshot de envío; se muestra el estado actual como referencia.
              </div>)}

            {/* Resumen */}
            <div className="row g-2 mb-2" style={{ fontSize: '.8rem' }}>
              {[['Régimen', regimenCorto(data.regimen)], ['Modalidad', data.modalidad_pago || '—'],
                ['Período', data.periodo_meses ? `${data.periodo_meses} m` : '—'],
                ['N.º Contrato', data.numero_contrato || 'Sin asignar'],
                ['Pob. susceptible', (data.pob_susceptible || 0).toLocaleString('es-CO')]].map(([l, v]) => (
                <div className="col-6 col-md-3" key={l}>
                  <div className="metric-card"><div className="metric-lbl">{l}</div>
                    <div className="fw-semibold">{v}</div></div>
                </div>))}
            </div>
            {/* Costos */}
            <div className="d-flex gap-3 mb-2" style={{ fontSize: '.85rem' }}>
              <span>Servicios: <strong style={{ color: '#0d6efd' }}>{cop(data.valor_total_servicios)}</strong></span>
              <span>Medicamentos: <strong style={{ color: '#fd7e14' }}>{cop(data.valor_total_medicamentos)}</strong></span>
              <span className="ms-auto">TOTAL: <strong style={{ color: '#198754' }}>{cop(data.valor_total)}</strong></span>
            </div>

            {/* Servicios */}
            <div className="sec-label">Servicios y Tecnologías ({servicios.length})</div>
            <div className="tbl-scroll" style={{ maxHeight: 220 }}>
              <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 820 }}>
                <thead><tr><th>PAT</th><th>Estadio</th><th>CUPS</th><th>Servicio</th>
                  <th>Pob.</th><th>Tarifa</th><th>Costo</th></tr></thead>
                <tbody>
                  {servicios.length === 0
                    ? <tr><td colSpan={7} className="text-center py-2 text-muted">Sin servicios.</td></tr>
                    : servicios.map((s, i) => (
                      <tr key={i}>
                        <td>{s.patologia}</td><td>{s.estadio}</td>
                        <td><code style={{ fontSize: '.66rem' }}>{s.codigo_cups}</code></td>
                        <td style={{ maxWidth: 240, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.descripcion}>{s.descripcion}</td>
                        <td className="text-center">{s.poblacion_esperada}</td>
                        <td className="text-end">{cop(s.tarifa)}</td>
                        <td className="text-end">{cop(s.costo_total)}</td>
                      </tr>))}
                </tbody>
              </table>
            </div>

            {/* Medicamentos */}
            <div className="sec-label mt-2">Medicamentos ({medicamentos.length})</div>
            <div className="tbl-scroll" style={{ maxHeight: 200 }}>
              <table className="table table-bordered s-tbl mb-0" style={{ minWidth: 720 }}>
                <thead><tr><th>CUM</th><th>Nombre</th><th>Pob.</th><th>Costo U.</th><th>Costo Mes</th></tr></thead>
                <tbody>
                  {medicamentos.length === 0
                    ? <tr><td colSpan={5} className="text-center py-2 text-muted">Sin medicamentos.</td></tr>
                    : medicamentos.map((m, i) => (
                      <tr key={i}>
                        <td><code style={{ fontSize: '.66rem' }}>{m.codigo_cum}</code></td>
                        <td style={{ maxWidth: 240, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={m.nombre}>{m.nombre}</td>
                        <td className="text-center">{m.poblacion}</td>
                        <td className="text-end">{cop(m.costo_unitario)}</td>
                        {/* Costo mensual (suma al valor de la NT, como el Excel); versiones antiguas: costo anual ÷ 12 */}
                        <td className="text-end">{cop(m.costo_mensual ?? Math.round((m.costo_anual || 0) / 12))}</td>
                      </tr>))}
                </tbody>
              </table>
            </div>
          </>)}
        </div>

        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </div>
  );
}
