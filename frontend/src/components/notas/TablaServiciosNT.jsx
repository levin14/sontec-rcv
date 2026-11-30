import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  listarServiciosNT, agregarServicioNT, editarServicioNT, eliminarServicioNT, catalogoServicios,
} from '../../api/notas';
import ModalAsignarTarifa from './ModalAsignarTarifa';
// Cálculo ÚNICO de servicios (fórmulas de la plantilla NT_RCV)
import { calcularServicio } from '../../utils/calculoServicio';

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
// Números con el formato del resto de la tabla (separador de miles y decimales fijos)
const num = (n, d) => Number(n || 0).toLocaleString('es-CO', { minimumFractionDigits: d, maximumFractionDigits: d });

// Columnas con ANCHO FIJO (px): la tabla conserva su forma sin importar las filas filtradas.
// [encabezado, ancho, clase del encabezado]
// Estadios en el orden clínico (1y2, 2, 3A, 3B, 4, 5, SIN ESTADIO); otros valores al final
const ORDEN_ESTADIO = ['1y2', '1', '2', '3', '3A', '3B', '4', '5', 'SIN ESTADIO'];
export const ordenarEstadios = (lista) => [...new Set(lista.filter(Boolean))].sort((a, b) => {
  const ia = ORDEN_ESTADIO.indexOf(a), ib = ORDEN_ESTADIO.indexOf(b);
  return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
});

const COLUMNAS = [
  ['PAT', 64, ''], ['ESTADIO', 96, ''], ['CUPS', 82, ''], ['Servicio / Tecnología', 300, ''],
  ['Agrupador', 220, ''], ['Frec.GPC', 110, ''], ['F.Anual', 78, 'text-end'], ['F.Mens.', 88, 'text-end'],
  ['Pob.Esp.', 84, 'text-end'], ['Cum.An.', 86, 'text-end'], ['Cum.Me.', 90, 'text-end'],
  // «Costo total» = N de la plantilla (TARIFA × Cum.Me. × Serv. habilitados); en la plantilla esa
  // columna aparece rotulada como un segundo «TARIFA»
  ['Tarifa', 104, 'text-end'], ['Costo total', 116, 'text-end'],
];
const ANCHO_TOTAL = COLUMNAS.reduce((a, [, w]) => a + w, 0);
const ANCHO_ACC = 104;   // columna de acciones (cuando la tabla es editable)

/**
 * Tabla "Servicios y Tecnologías" de una NT (modo edición).
 * Permite agregar (desde catálogo), editar población/tarifa y eliminar; tras
 * cada cambio informa el resumen de costos al padre (onResumen).
 *
 * enConcertacion (vista de Contrataciones): en lugar de "Agregar tecnología" se
 * muestra "Asignar tarifa", que aplica una tarifa a TODAS las filas con el mismo CUPS.
 *
 * periodo: meses con que se calculan las columnas (en Concertación, el período que se está
 *   simulando con «Calcular»); si no se indica, el período guardado de la NT.
 * onTotalPeriodo(total): valor de los servicios en ese período (Σ Costo total × período),
 *   calculado con la función única calcularServicio, para el resumen de costos.
 */
export default function TablaServiciosNT({ idNt, editable = true, onResumen, enConcertacion = false,
                                           periodo, onTotalPeriodo }) {
  const [items, setItems] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [fPat, setFPat] = useState('');
  const [fEst, setFEst] = useState('');     // filtro por ESTADIO
  const [fCups, setFCups] = useState('');   // filtro por código CUPS
  const [fGpc, setFGpc] = useState('');     // filtro por Frec.GPC
  const [fQ, setFQ] = useState('');
  const [modal, setModal] = useState(false);
  const [tarifaCups, setTarifaCups] = useState(null);   // null | '' (elegir CUPS) | código CUPS preseleccionado
  const [aviso, setAviso] = useState('');
  const [periodoNt, setPeriodoNt] = useState(12);     // período guardado de la NT (lo envía el backend)

  const cargar = useCallback(() => {
    setCargando(true); setError('');
    listarServiciosNT(idNt)
      .then(r => {
        if (r.success) {
          setItems(r.data.items || []); setPeriodoNt(r.data.periodo_meses || 12); onResumen?.(r.data.resumen);
        }
        else setError(r.message || 'No se pudieron cargar los servicios.');
      })
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [idNt, onResumen]);
  useEffect(() => { cargar(); }, [cargar]);

  async function guardarFila(it) {
    const r = await editarServicioNT(idNt, it.id, {
      poblacion_esperada: Math.round(it.poblacion_esperada || 0),
      tarifa: Math.round(it.tarifa || 0),
    });
    if (r.success) { onResumen?.(r.data); cargar(); }
  }
  async function borrar(it) {
    if (!window.confirm('¿Eliminar este servicio de la NT?')) return;
    const r = await eliminarServicioNT(idNt, it.id);
    if (r.success) { onResumen?.(r.data); cargar(); }
  }
  function setFila(i, campo, val) {
    setItems(xs => { const c = [...xs]; c[i] = { ...c[i], [campo]: Math.max(0, Number(val) || 0) }; return c; });
  }

  // Columnas calculadas de cada fila con la función ÚNICA, para el período indicado (o el de la NT).
  // Se recalculan al editar población o tarifa en la fila, o al cambiar el período en Concertación.
  const periodoCalc = Number(periodo) || periodoNt;
  const calc = useMemo(() => items.map(s => calcularServicio({
    periodo: periodoCalc, periodicidad: s.frec_gpc, poblacion: s.poblacion_esperada,
    tarifa: s.tarifa, serviciosHabilitados: s.servicios_habilitados,
  })), [items, periodoCalc]);
  const totalPeriodo = useMemo(() => calc.reduce((a, r) => a + r.valor_periodo, 0), [calc]);
  useEffect(() => { if (items.length) onTotalPeriodo?.(totalPeriodo); }, [totalPeriodo, items.length, onTotalPeriodo]);

  // Edición fila por fila (inputs de Pob.Esp. y Tarifa): solo en la vista de Proyección.
  // En Concertación los valores se muestran como texto; la tarifa se cambia con "Asignar tarifa".
  const enLinea = editable && !enConcertacion;

  // Opciones de los filtros: valores presentes en los servicios de la NT
  const estadios = ordenarEstadios(items.map(s => s.estadio));
  const frecuencias = [...new Set(items.map(s => s.frec_gpc).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es'));

  // Filtro local de la tabla (patología, estadio, CUPS, Frec.GPC y búsqueda)
  const vis = items.map((s, i) => ({ ...s, _i: i })).filter(s =>
    (!fPat || (s.patologia || '').toUpperCase().replace(/^MIXTOS$/, 'MIXTO') === fPat) &&
    (!fEst || (s.estadio || '') === fEst) &&
    (!fCups || (s.codigo_cups || '').toLowerCase().includes(fCups.trim().toLowerCase())) &&
    (!fGpc || (s.frec_gpc || '') === fGpc) &&
    (!fQ || (s.codigo_cups || '').toLowerCase().includes(fQ.toLowerCase())
         || (s.descripcion || '').toLowerCase().includes(fQ.toLowerCase())));
  const limpiar = () => { setFPat(''); setFEst(''); setFCups(''); setFGpc(''); setFQ(''); };

  return (
    <div>
      <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
        <select className="form-select form-select-sm w-auto" value={fPat} onChange={e => setFPat(e.target.value)}>
          <option value="">Todas las patologías</option>
          <option value="DM">DM</option><option value="HTA">HTA</option><option value="MIXTO">MIXTO</option>
        </select>
        {/* Filtros por ESTADIO, CUPS y Frec.GPC (a la derecha de la patología) */}
        <select className="form-select form-select-sm w-auto" value={fEst} onChange={e => setFEst(e.target.value)} aria-label="Estadio">
          <option value="">Estadio: todos</option>
          {estadios.map(e => <option key={e} value={e}>{e}</option>)}
        </select>
        <input className="form-control form-control-sm" placeholder="CUPS" style={{ width: 110 }}
               value={fCups} onChange={e => setFCups(e.target.value)} aria-label="Código CUPS" />
        <select className="form-select form-select-sm w-auto" value={fGpc} onChange={e => setFGpc(e.target.value)} aria-label="Frecuencia GPC">
          <option value="">Frec.GPC: todas</option>
          {frecuencias.map(g => <option key={g} value={g}>{g}</option>)}
        </select>
        <input className="form-control form-control-sm" placeholder="🔍 CUPS o descripción…"
               style={{ maxWidth: 220 }} value={fQ} onChange={e => setFQ(e.target.value)} />
        <button className="btn btn-xs btn-outline-secondary" onClick={limpiar}>Limpiar</button>
        {/* Contrataciones: "Asignar tarifa" (por CUPS). Proyección: "Agregar tecnología" */}
        {editable && enConcertacion && (
          <button className="btn btn-xs btn-primary" onClick={() => setTarifaCups('')}
                  title="Asignar una tarifa a todas las filas con el mismo código CUPS">
            <i className="fas fa-tags me-1"></i>Asignar tarifa
          </button>)}
        {editable && !enConcertacion && (
          <button className="btn btn-xs btn-outline-info" onClick={() => setModal(true)}>
            <i className="fas fa-plus me-1"></i>Agregar tecnología
          </button>)}
        <span className="ms-auto small text-muted">{vis.length} filas</span>
      </div>

      {aviso && (
        <div className="alert alert-success py-2 d-flex align-items-center">
          <i className="fas fa-circle-check me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}
      {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
        <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

      {/* Tabla ESTABLE al filtrar: table-layout fijo con anchos por columna (<colgroup>) y
          contenedor de alto fijo. Así no cambia de ancho, de alto ni "salta" según las filas visibles. */}
      <div className="tbl-scroll" style={{ height: 460 }}>
        <table className="table table-hover s-tbl tabla-fija mb-0" style={{ width: ANCHO_TOTAL + (editable ? ANCHO_ACC : 0) }}>
          <colgroup>
            {COLUMNAS.map(([, w], i) => <col key={i} style={{ width: w }} />)}
            {editable && <col style={{ width: ANCHO_ACC }} />}
          </colgroup>
          <thead><tr>
            {COLUMNAS.map(([t, , cls], i) => <th key={i} className={cls}>{t}</th>)}
            {editable && <th>Acc.</th>}
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={editable ? 14 : 13} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && vis.length === 0 && (
              <tr><td colSpan={editable ? 14 : 13} className="text-center py-4 text-muted">
                {items.length > 0 ? 'Ningún servicio coincide con los filtros.'
                  : enConcertacion ? 'Sin servicios.' : 'Sin servicios. Usa “Agregar tecnología”.'}</td></tr>)}
            {vis.map(s => {
              const bc = s.patologia === 'DM' ? '#2980b9' : s.patologia === 'HTA' ? '#c0392b' : '#8e44ad';
              // Columnas de la plantilla calculadas con la función única (H, I, K, L y N)
              const r = calc[s._i];
              return (
                <tr key={s.id}>
                  <td><span className="badge" style={{ background: bc }}>{s.patologia}</span></td>
                  <td><span className="badge bg-secondary" style={{ fontSize: '.65rem' }}>{s.estadio}</span></td>
                  <td><code style={{ fontSize: '.67rem' }}>{s.codigo_cups}</code></td>
                  {/* Textos largos en una línea con "…" (el completo en el tooltip): no alteran el ancho */}
                  <td className="celda-corta" style={{ fontSize: '.67rem' }} title={s.descripcion}>{s.descripcion}</td>
                  <td className="celda-corta" style={{ fontSize: '.65rem' }} title={s.desc_agrupador || ''}>{s.desc_agrupador || ''}</td>
                  <td><span className="badge bg-light text-dark border" style={{ fontSize: '.64rem' }}>{s.frec_gpc || '—'}</span></td>
                  <td className="text-end tabular">{num(r.frec_anual, 2)}</td>
                  <td className="text-end tabular">{num(r.frec_mensual, 4)}</td>
                  {/* Pob.Esp.: texto en Concertación; campo editable solo en Proyección */}
                  <td className="text-end tabular">{enLinea
                    ? <input type="number" min={0} value={s.poblacion_esperada}
                             onChange={e => setFila(s._i, 'poblacion_esperada', e.target.value)} />
                    : num(s.poblacion_esperada, 0)}</td>
                  <td className="text-end tabular">{num(r.cumplimiento_anual, 2)}</td>
                  <td className="text-end tabular">{num(r.cumplimiento_mensual, 4)}</td>
                  {/* Tarifa: texto en Concertación (se cambia con "Asignar tarifa"); campo solo en Proyección */}
                  <td className="text-end tabular">{enLinea
                    ? <input type="number" min={0} value={s.tarifa}
                             onChange={e => setFila(s._i, 'tarifa', e.target.value)} />
                    : cop(s.tarifa)}</td>
                  <td className="text-end tabular" style={{ fontWeight: 600, color: '#155724' }}
                      title={`Valor en ${periodoCalc} mes(es): ${cop(r.valor_periodo)}`}>{cop(r.costo_total)}</td>
                  {editable && (
                    <td className="text-nowrap">
                      {/* Contrataciones: asignar tarifa tomando el CUPS de esta fila */}
                      {enConcertacion && (
                        <button className="btn btn-xs btn-outline-primary me-1" title={`Asignar tarifa a todas las filas del CUPS ${s.codigo_cups}`}
                                onClick={() => setTarifaCups(s.codigo_cups)}>
                          <i className="fas fa-tags"></i></button>)}
                      {/* Guardar fila: solo donde hay campos editables (Proyección) */}
                      {enLinea && (
                        <button className="btn btn-xs btn-outline-success me-1" title="Guardar" onClick={() => guardarFila(s)}>
                          <i className="fas fa-floppy-disk"></i></button>)}
                      <button className="btn btn-xs btn-outline-danger" title="Eliminar" onClick={() => borrar(s)}>
                        <i className="fas fa-trash"></i></button>
                    </td>)}
                </tr>);
            })}
          </tbody>
        </table>
      </div>

      {modal && <ModalAgregarServicio idNt={idNt} onCerrar={() => setModal(false)}
                   onAgregado={(res) => { setModal(false); onResumen?.(res); cargar(); }} />}
      {tarifaCups !== null && (
        <ModalAsignarTarifa idNt={idNt} items={items} periodo={periodoCalc} cupsInicial={tarifaCups} onCerrar={() => setTarifaCups(null)}
          onAsignado={(r) => {
            setTarifaCups(null); onResumen?.(r); cargar();
            setAviso(`Tarifa ${cop(r.tarifa)} asignada a ${r.filas_actualizadas} fila(s) del CUPS ${r.codigo_cups}.`);
          }} />)}
    </div>
  );
}

/** Modal para agregar un servicio desde el catálogo nt_cv_catalogo_servicios. */
function ModalAgregarServicio({ idNt, onCerrar, onAgregado }) {
  const [cat, setCat] = useState([]);
  const [sel, setSel] = useState('');
  const [pob, setPob] = useState(0);
  const [tarifa, setTarifa] = useState('');
  const [q, setQ] = useState('');
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    catalogoServicios({ q: q || undefined, por_pagina: 300 }).then(r => r.success && setCat(r.data.data));
  }, [q]);

  const elegido = cat.find(c => String(c.id) === String(sel));
  useEffect(() => { if (elegido) setTarifa(elegido.tarifa_referencia ?? 0); }, [sel]); // eslint-disable-line

  async function agregar() {
    if (!sel) return;
    setGuardando(true);
    try {
      const r = await agregarServicioNT(idNt, {
        id_catalogo: Number(sel), poblacion_esperada: Math.round(pob || 0),
        tarifa: tarifa === '' ? undefined : Math.round(tarifa),
      });
      if (r.success) onAgregado(r.data);
    } finally { setGuardando(false); }
  }

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec" onClick={e => e.stopPropagation()} style={{ maxWidth: 680 }}>
        <div className="modal-sontec-head">
          <strong><i className="fas fa-stethoscope me-2"></i>Agregar Servicio / Tecnología</strong>
          <button className="btn-close" onClick={onCerrar}></button>
        </div>
        <div className="modal-sontec-body">
          <label className="form-label-xs">Buscar en el catálogo</label>
          <input className="form-control form-control-sm mb-2" placeholder="🔍 CUPS o descripción…"
                 value={q} onChange={e => setQ(e.target.value)} />
          <label className="form-label-xs">Servicio / Tecnología</label>
          <select className="form-select form-select-sm mb-2" value={sel} onChange={e => setSel(e.target.value)}>
            <option value="">— Seleccionar del catálogo —</option>
            {cat.map(c => (
              <option key={c.id} value={c.id}>
                {c.patologia} · {c.estadio} · {c.codigo_cups} — {c.descripcion}
              </option>))}
          </select>
          <div className="row g-2">
            <div className="col">
              <label className="form-label-xs">Población esperada</label>
              <input type="number" min={0} className="form-control form-control-sm"
                     value={pob} onChange={e => setPob(e.target.value)} />
            </div>
            <div className="col">
              <label className="form-label-xs">Tarifa (COP)</label>
              <input type="number" min={0} className="form-control form-control-sm"
                     value={tarifa} onChange={e => setTarifa(e.target.value)} />
            </div>
          </div>
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-success" disabled={!sel || guardando} onClick={agregar}>
            <i className="fas fa-check me-1"></i>Agregar
          </button>
        </div>
      </div>
    </div>
  );
}
