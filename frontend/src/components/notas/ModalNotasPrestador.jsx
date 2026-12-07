import { useState, useEffect, useCallback, useMemo } from 'react';
import { notasDePrestador } from '../../api/notas';
import Regimen from '../Regimen';
import EstadoNT from '../ciclo/EstadoNT';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const num = (n) => Number(n || 0).toLocaleString('es-CO');
const fecha = (s) => (s ? String(s).slice(0, 10) : '—');

// Estado de la NT: etapa del ciclo (①②③) + etiqueta, del ciclo de vida compartido
function BadgeEstado({ estado }) {
  return <EstadoNT estado={(estado || '').toUpperCase()} />;
}

/**
 * Modal "Ver NT" de un prestador (paso 1 de Nueva Nota Técnica RCV).
 *  - Pestaña VIGENTES (por defecto): cobertura activa (periodo_fin >= hoy).
 *  - Pestaña HISTÓRICO: NT de un año (los años salen del backend).
 *  - Indicadores del listado mostrado: NT, con contrato, población y valor total.
 *  - Cada NT se abre en una pestaña nueva del navegador.
 * Se cierra con la X, con Cerrar, con Esc o haciendo clic fuera (es solo de consulta).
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

  // Cerrar con la tecla Esc
  useEffect(() => {
    const esc = (e) => e.key === 'Escape' && onCerrar();
    document.addEventListener('keydown', esc);
    return () => document.removeEventListener('keydown', esc);
  }, [onCerrar]);

  const notas = data.notas || [];
  const anios = data.anios || [];
  // Indicadores del listado que se está viendo
  const resumen = useMemo(() => ({
    total: notas.length,
    conContrato: notas.filter(n => String(n.numero_contrato || '').trim()).length,
    poblacion: notas.reduce((a, n) => a + Number(n.pob_susceptible || 0), 0),
    valor: notas.reduce((a, n) => a + Number(n.costo_total || 0), 0),
  }), [notas]);

  const ubicacion = [prestador.municipio, prestador.departamento].filter(Boolean).join(', ');

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 1240 }}
           role="dialog" aria-modal="true" aria-labelledby="titulo-notas-prestador">
        {/* Encabezado: título + datos del prestador en una línea */}
        <div className="modal-sontec-head">
          <div style={{ minWidth: 0 }}>
            <strong id="titulo-notas-prestador"><i className="fas fa-folder-open me-2"></i>Notas técnicas del prestador</strong>
            <div className="text-muted mt-1" style={{ fontSize: '.8rem' }}>
              <span className="fw-semibold text-dark">{prestador.razon_social}</span>
              {' · '}Cód. <code>{prestador.codigo_habilitacion}</code>
              {prestador.nit && <>{' · '}NIT <code>{prestador.nit}</code></>}
              {ubicacion && <>{' · '}{ubicacion}</>}
            </div>
          </div>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button>
        </div>

        <div className="modal-sontec-body">
          {/* Pestañas Vigentes / Histórico (+ año) y conteo a la derecha */}
          <div className="d-flex align-items-end gap-2 mb-3">
            <ul className="nav nav-tabs flex-grow-1 mb-0">
              <li className="nav-item">
                <button className={`nav-link${!anio ? ' active' : ''}`} onClick={() => setAnio(null)}>
                  <i className="fas fa-circle-check me-1"></i>Vigentes
                </button>
              </li>
              <li className="nav-item">
                <button className={`nav-link${anio ? ' active' : ''}`} disabled={anios.length === 0}
                        title={anios.length === 0 ? 'El prestador no tiene notas técnicas' : 'Notas técnicas por año'}
                        onClick={() => setAnio(anios[0] || new Date().getFullYear())}>
                  <i className="fas fa-clock-rotate-left me-1"></i>Histórico
                </button>
              </li>
              {anio && (
                <li className="nav-item d-flex align-items-center ms-2 pb-1">
                  <select className="form-select form-select-sm" style={{ width: 100 }} value={anio}
                          onChange={e => setAnio(Number(e.target.value))} aria-label="Año">
                    {anios.map(a => <option key={a} value={a}>{a}</option>)}
                  </select>
                </li>)}
            </ul>
          </div>

          {/* Indicadores del listado mostrado: compactos, etiqueta y valor en una sola línea */}
          <div className="row g-2 mb-2">
            {[
              ['Notas técnicas', num(resumen.total)],
              ['Con contrato', num(resumen.conContrato)],
              ['Población susceptible', num(resumen.poblacion)],
              ['Valor total', cop(resumen.valor)],
            ].map(([lbl, val]) => (
              <div className="col-6 col-md-3" key={lbl}>
                <div className="metric-card metric-card-inline justify-content-between h-100">
                  <div className="metric-lbl">{lbl}</div>
                  <div className="metric-val" style={{ fontSize: 15 }}>{val}</div>
                </div>
              </div>))}
          </div>

          {error && <div className="alert alert-danger py-2"><i className="fas fa-circle-exclamation me-2"></i>{error}</div>}

          <div className="tbl-scroll" style={{ maxHeight: 380 }}>
            <table className="table table-hover s-tbl" style={{ minWidth: 1000 }}>
              <thead><tr>
                <th>Código NT</th><th>Cobertura</th><th>Modalidad</th><th className="text-center">Rég.</th>
                <th>N.º Contrato</th><th>Vigencia contrato</th><th className="text-end">Pob.</th>
                <th className="text-end">Costo total</th><th>Estado</th><th></th>
              </tr></thead>
              <tbody>
                {cargando && <tr><td colSpan={10} className="text-center py-4 text-muted">
                  <span className="spinner-border spinner-border-sm me-2"></span>Cargando…</td></tr>}
                {!cargando && notas.length === 0 && (
                  <tr><td colSpan={10} className="text-center py-5 text-muted">
                    <i className="fas fa-folder-open fa-2x d-block mb-2 opacity-25"></i>
                    {anio ? `Este prestador no tiene notas técnicas del año ${anio}.`
                          : 'Este prestador no tiene notas técnicas vigentes.'}
                    {!anio && anios.length > 0 && (
                      <div className="mt-2"><button className="btn btn-sm btn-outline-secondary" onClick={() => setAnio(anios[0])}>
                        <i className="fas fa-clock-rotate-left me-1"></i>Ver histórico</button></div>)}
                  </td></tr>)}
                {!cargando && notas.map(n => (
                  <tr key={n.id}>
                    {/* La fecha de creación va en el tooltip del código (el año se elige en "Histórico") */}
                    <td><code title={`Creada el ${fecha(n.created_at)}`}>{n.codigo_nt}</code></td>
                    {/* Cobertura de la NT: fechas + meses + vigente/vencida */}
                    <td className="text-nowrap">
                      {fecha(n.periodo_inicio)} → {fecha(n.periodo_fin)}
                      {n.periodo_meses ? <span className="text-muted"> · {n.periodo_meses} m</span> : null}
                      <span className={`badge ms-2 ${n.vigente ? 'bg-success' : 'bg-secondary'}`}>{n.vigente ? 'Vigente' : 'Vencida'}</span>
                    </td>
                    <td>{n.modalidad_pago || '—'}</td>
                    <td className="text-center"><Regimen valor={n.regimen} /></td>
                    <td className="text-nowrap">{n.numero_contrato ? <code>{n.numero_contrato}</code> : <span className="text-muted">Sin asignar</span>}</td>
                    <td className="text-nowrap">{n.fecha_inicio
                      ? <>{fecha(n.fecha_inicio)} → {fecha(n.fecha_fin)}</>
                      : <span className="text-muted">—</span>}</td>
                    <td className="text-end tabular">{num(n.pob_susceptible)}</td>
                    <td className="text-end tabular">{cop(n.costo_total)}</td>
                    <td><BadgeEstado estado={n.estado} /></td>
                    <td className="text-end">
                      {/* Consulta la NT en una PESTAÑA NUEVA, en SOLO LECTURA (?ver=1): este modal es «Ver NT»
                          (antes abría en modo edición). Para editar: «Editar NT» en Notas Técnicas RCV. */}
                      <button className="btn btn-xs btn-outline-primary" title="Ver la NT (solo lectura) en una pestaña nueva"
                              onClick={() => window.open(`/notas/${n.id}?ver=1`, '_blank', 'noopener')}>
                        <i className="fas fa-up-right-from-square me-1"></i>Ver
                      </button>
                    </td>
                  </tr>))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Pie: criterio de vigencia (informativo) + Cerrar */}
        <div className="modal-sontec-foot align-items-center">
          {data.criterio_vigencia && (
            <span className="me-auto text-muted" style={{ fontSize: '.72rem' }}>
              <i className="fas fa-circle-info me-1"></i>{data.criterio_vigencia}
            </span>)}
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </div>
  );
}
