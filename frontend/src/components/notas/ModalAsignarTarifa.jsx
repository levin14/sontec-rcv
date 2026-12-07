import { useState, useEffect, useMemo, useRef } from 'react';
import { asignarTarifaCups } from '../../api/notas';
// Cálculo ÚNICO de servicios (fórmulas de la plantilla NT_RCV)
import { calcularServicio } from '../../utils/calculoServicio';

const cop = (n) => '$' + Math.round(Number(n) || 0).toLocaleString('es-CO');
const num = (n, d = 2) => Number(n || 0).toLocaleString('es-CO', { maximumFractionDigits: d });
const COLOR_PAT = { DM: 'bg-info text-dark', HTA: 'bg-danger', MIXTO: 'bg-primary', MIXTOS: 'bg-primary' };

/**
 * Modal "Asignar tarifa por CUPS" (vista de Contrataciones en Concertación).
 *
 *  1. Elegir el CUPS: buscador + lista con los CUPS de la NT (filas, tarifa actual, costo).
 *     Si se abre desde una fila, el CUPS ya viene seleccionado.
 *  2. Escribir la tarifa (o reutilizar una de las tarifas actuales con un clic).
 *  3. Ver el efecto antes de confirmar: filas, costo actual, costo nuevo, diferencia
 *     y el detalle de las filas afectadas.
 * La tarifa se aplica a TODAS las filas de la NT con ese CUPS (endpoint acotado a la NT). Es un AJUSTE de
 * Concertación sobre el valor unitario que trae el catálogo de tarifas por CUPS (el catálogo no cambia).
 * Valor de cada fila = VALOR TOTAL de la V2 (O = valor unitario × intervenciones anuales).
 * Teclado: Esc cierra · Enter asigna (si los datos son válidos).
 */
export default function ModalAsignarTarifa({ idNt, items, periodo = 12, cupsInicial, onCerrar, onAsignado }) {
  // Una fila de servicio calculada con la función única para el período, con la tarifa indicada
  const calc = (f, tarifa) => calcularServicio({
    periodo, periodicidad: f.frec_gpc, poblacion: f.poblacion_esperada, valorUnitario: tarifa,
  });
  // Valor de las filas en la NT (Σ Valor total, como el =SUM(O…) de la V2) con una tarifa dada
  const valorFilas = (filas, tarifa) => filas.reduce((a, f) => a + calc(f, tarifa ?? f.tarifa).valor_total, 0);
  // CUPS presentes en la NT con sus filas, tarifas actuales y costo
  const grupos = useMemo(() => {
    const m = new Map();
    items.forEach(s => {
      const k = String(s.codigo_cups || '').trim();
      if (!k) return;
      const g = m.get(k) || { cups: k, descripcion: s.descripcion, filas: [] };
      g.filas.push(s); m.set(k, g);
    });
    return [...m.values()].map(g => {
      const tarifas = [...new Set(g.filas.map(f => Number(f.tarifa || 0)))].sort((a, b) => a - b);
      return { ...g, tarifas, costo: valorFilas(g.filas) };          // valor actual en el período
    }).sort((a, b) => a.cups.localeCompare(b.cups));
  }, [items, periodo]); // eslint-disable-line

  const [cups, setCups] = useState(cupsInicial || '');
  const [buscar, setBuscar] = useState('');
  const [tarifa, setTarifa] = useState('');
  const [verFilas, setVerFilas] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');
  const refTarifa = useRef(null);
  const refSel = useRef(null);

  const g = grupos.find(x => x.cups === cups);
  // Lista filtrada (por código o descripción); el seleccionado siempre se muestra
  const txt = buscar.trim().toLowerCase();
  const lista = grupos.filter(x => !txt || x.cups.toLowerCase().includes(txt) || (x.descripcion || '').toLowerCase().includes(txt) || x.cups === cups);

  // Al elegir un CUPS: si todas sus filas tienen la misma tarifa se propone esa; foco en la tarifa
  useEffect(() => {
    setTarifa(g && g.tarifas.length === 1 ? String(g.tarifas[0]) : '');
    setVerFilas(false); setError('');
    if (g) setTimeout(() => refTarifa.current?.focus(), 0);
  }, [cups]); // eslint-disable-line
  // Si viene preseleccionado desde una fila, se lleva a la vista en la lista
  useEffect(() => { refSel.current?.scrollIntoView({ block: 'nearest' }); }, []);

  const nuevaTarifa = Number(tarifa) || 0;
  const costoNuevo = g ? valorFilas(g.filas, nuevaTarifa) : 0;       // valor nuevo en el período
  const diferencia = g ? costoNuevo - g.costo : 0;
  const valido = !!g && tarifa !== '' && Number(tarifa) >= 0;
  const sinCambio = valido && g.tarifas.length === 1 && g.tarifas[0] === nuevaTarifa;

  async function asignar() {
    if (!valido || guardando) return;
    setGuardando(true); setError('');
    try {
      const r = await asignarTarifaCups(idNt, cups, Math.round(nuevaTarifa));
      if (r.success) onAsignado(r.data); else setError(r.message);
    } catch (e) { setError(e.response?.data?.message || e.message); }
    finally { setGuardando(false); }
  }

  // Teclado: Esc cierra · Enter (en la tarifa) asigna
  useEffect(() => {
    const tecla = (e) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', tecla);
    return () => document.removeEventListener('keydown', tecla);
  }, [onCerrar]);

  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 820 }} role="dialog" aria-modal="true" aria-labelledby="titulo-tarifa">
        <div className="modal-sontec-head">
          <div>
            <strong id="titulo-tarifa"><i className="fas fa-tags me-2"></i>Asignar tarifa por CUPS</strong>
            <div className="text-muted mt-1" style={{ fontSize: '.78rem' }}>
              La tarifa se aplica a <strong>todas</strong> las filas de esta NT con el código CUPS elegido.</div>
          </div>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button>
        </div>

        <div className="modal-sontec-body">
          {error && <div className="alert alert-danger py-2"><i className="fas fa-triangle-exclamation me-2"></i>{error}</div>}

          {/* ── 1. CUPS ── */}
          <div className="d-flex align-items-center mb-1">
            <span className="form-label-xs mb-0">1 · Código CUPS *</span>
            <span className="ms-auto text-muted" style={{ fontSize: '.72rem' }}>{grupos.length} CUPS en la NT</span>
          </div>
          <input className="form-control form-control-sm mb-2" placeholder="🔍 Buscar por código o descripción…"
                 value={buscar} onChange={e => setBuscar(e.target.value)} autoFocus={!cupsInicial} />
          <div className="tbl-scroll" style={{ maxHeight: 190 }}>
            <table className="table table-hover s-tbl mb-0">
              <thead><tr><th style={{ width: 28 }}></th><th>CUPS</th><th>Descripción</th>
                <th className="text-center">Filas</th><th className="text-end">Tarifa actual</th></tr></thead>
              <tbody>
                {lista.length === 0 && <tr><td colSpan={5} className="text-center text-muted py-3">Ningún CUPS coincide con «{buscar}».</td></tr>}
                {lista.map(x => {
                  const sel = x.cups === cups;
                  return (
                    <tr key={x.cups} ref={sel ? refSel : undefined} onClick={() => setCups(x.cups)}
                        className={sel ? 'table-active' : ''} style={{ cursor: 'pointer' }} aria-selected={sel}>
                      <td className="text-center"><input type="radio" className="form-check-input" checked={sel} readOnly tabIndex={-1} /></td>
                      <td><code>{x.cups}</code></td>
                      <td title={x.descripcion} style={{ maxWidth: 380, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{x.descripcion}</td>
                      <td className="text-center">{x.filas.length}</td>
                      <td className="text-end tabular">{x.tarifas.length === 1 ? cop(x.tarifas[0])
                        : <span title={x.tarifas.map(cop).join(' · ')}>{x.tarifas.length} valores</span>}</td>
                    </tr>);
                })}
              </tbody>
            </table>
          </div>

          {/* ── 2. Tarifa ── */}
          <div className="form-label-xs mt-3 mb-1">2 · Tarifa a asignar (COP) *</div>
          <div className="row g-2 align-items-start">
            <div className="col-md-5">
              <div className="input-group input-group-sm">
                <span className="input-group-text">$</span>
                <input ref={refTarifa} type="number" min={0} className="form-control" value={tarifa} disabled={!g}
                       placeholder={g ? 'Ej. 50000' : 'Elija primero un CUPS'}
                       onChange={e => setTarifa(e.target.value)}
                       onKeyDown={e => { if (e.key === 'Enter') asignar(); }} />
              </div>
              {tarifa !== '' && <small className="text-muted" style={{ fontSize: '.72rem' }}>{cop(tarifa)}</small>}
            </div>
            {/* Tarifas actuales del CUPS: un clic las reutiliza */}
            {g && (
              <div className="col-md-7 d-flex flex-wrap align-items-center gap-1" style={{ fontSize: '.72rem' }}>
                <span className="text-muted me-1">Tarifas actuales:</span>
                {g.tarifas.map(v => (
                  <button key={v} type="button" className="btn btn-xs btn-outline-secondary" onClick={() => setTarifa(String(v))}
                          title="Usar esta tarifa">{cop(v)}</button>))}
              </div>)}
          </div>

          {/* ── Efecto ── */}
          {g && tarifa !== '' && (
            <>
              <div className="row g-2 mt-2">
                {/* Etiqueta arriba y valor abajo: así el valor nunca se corta */}
                {[
                  ['Filas que cambian', num(g.filas.length, 0), ''],
                  ['Valor total actual', cop(g.costo), ''],
                  ['Valor total nuevo', cop(costoNuevo), 'fw-semibold'],
                  ['Diferencia en la NT', `${diferencia >= 0 ? '+' : '−'}${cop(Math.abs(diferencia))}`,
                    diferencia > 0 ? 'text-danger fw-semibold' : diferencia < 0 ? 'text-success fw-semibold' : ''],
                ].map(([lbl, val, cls]) => (
                  <div className="col-6 col-md-3" key={lbl}>
                    <div className="metric-card h-100" style={{ padding: '6px 10px', minWidth: 0 }}>
                      <div className="metric-lbl mt-0">{lbl}</div>
                      <div className={`tabular text-nowrap ${cls}`} style={{ fontSize: 15 }}>{val}</div>
                    </div>
                  </div>))}
              </div>
              {sinCambio && <div className="text-muted mt-2" style={{ fontSize: '.74rem' }}>
                <i className="fas fa-circle-info me-1"></i>Las filas de este CUPS ya tienen esa tarifa.</div>}

              {/* Detalle de las filas afectadas (plegable) */}
              <button type="button" className="btn btn-link btn-sm px-0 mt-2" onClick={() => setVerFilas(v => !v)}>
                <i className={`fas fa-chevron-${verFilas ? 'up' : 'down'} me-1`}></i>
                {verFilas ? 'Ocultar' : 'Ver'} las {g.filas.length} fila(s) afectadas
              </button>
              {verFilas && (
                <div className="tbl-scroll mt-1" style={{ maxHeight: 200 }}>
                  <table className="table s-tbl mb-0">
                    <thead><tr><th>Pat.</th><th>Estadio</th><th className="text-end">Pob.</th><th className="text-end" title="Frecuencia de uso (K)">Frec. uso</th>
                      <th className="text-end">Tarifa actual</th><th className="text-end">Tarifa nueva</th>
                      <th className="text-end">Valor total actual</th><th className="text-end">Valor total nuevo</th></tr></thead>
                    <tbody>
                      {g.filas.map(f => {
                        // Valor total (O = N × L) de la fila con la tarifa actual y con la nueva
                        const actual = calc(f, f.tarifa);
                        const nuevo = calc(f, nuevaTarifa).valor_total;
                        return (
                          <tr key={f.id}>
                            <td><span className={`badge ${COLOR_PAT[f.patologia] || 'bg-secondary'}`}>{f.patologia}</span></td>
                            <td>{f.estadio}</td>
                            <td className="text-end tabular">{num(f.poblacion_esperada, 0)}</td>
                            <td className="text-end tabular">{num(actual.frecuencia_uso)}</td>
                            <td className="text-end tabular text-muted">{cop(f.tarifa)}</td>
                            <td className="text-end tabular fw-semibold">{cop(nuevaTarifa)}</td>
                            <td className="text-end tabular text-muted">{cop(actual.valor_total)}</td>
                            <td className="text-end tabular">{cop(nuevo)}</td>
                          </tr>);
                      })}
                    </tbody>
                  </table>
                </div>)}
            </>)}
        </div>

        <div className="modal-sontec-foot align-items-center">
          <span className="me-auto text-muted" style={{ fontSize: '.72rem' }}>
            <i className="fas fa-keyboard me-1"></i>Enter asigna · Esc cierra</span>
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-primary" disabled={!valido || guardando} onClick={asignar}>
            <i className={`fas ${guardando ? 'fa-spinner fa-spin' : 'fa-check'} me-1`}></i>
            {g ? `Asignar ${tarifa !== '' ? cop(tarifa) + ' ' : ''}a ${g.filas.length} fila(s)` : 'Asignar'}</button>
        </div>
      </div>
    </div>
  );
}
