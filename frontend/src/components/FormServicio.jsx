import CampoLectura from './CampoLectura';
// Cálculo ÚNICO de servicios (fórmulas de la plantilla NT_RCV)
import {
  calcularServicio, PERIODICIDADES, ETIQUETA_PERIODICIDAD, esUnicaVez,
} from '../utils/calculoServicio';

/* ════════════════════════════════════════════════════════════════════
   Formulario ÚNICO de un Servicio / Tecnología (campos, orden, cálculo y diseño).
   Lo usan:
     · «Modificar Tecnologías» → «Nuevo / Editar servicio» (destino: el CATÁLOGO)
     · «Editar NT» → «Agregar Servicio / Tecnología» (destino: los servicios de ESA NT)
   El destino lo maneja cada pantalla; aquí solo vive el formulario, para que no haya
   diferencias entre los dos.

   Secciones (mismo orden en los dos):
     1. Identificación:      Patología · Estadio · CUPS · (Estado) · Descripción · Agrupador
     2. Frecuencia y tarifa: Frec. según GPC · Servicios habilitados · Tarifa
     3. Cálculo según la plantilla: Período · Población · % → Frec. anual (H), Frec. mensual (I),
        Cumpl. anual (K), Cumpl. mensual (L) y Costo total (N), con calcularServicio.

   Props:
     servicio   { patologia, estadio, codigo_cups, descripcion, desc_agrupador, frec_gpc,
                  servicios_habilitados, tarifa_referencia, activo }
     onCampo(k, v)  cambia un campo; sin onCampo todo es solo lectura
     editables      campos que se editan con onCampo (por defecto todos)
     cups           { opciones: [{ id, codigo_cups, descripcion, deshabilitado, nota }], valor, onChange }
                    → el CUPS es un select para ELEGIR un servicio del catálogo (Editar NT)
     mostrarEstado  muestra el campo Estado (Activo / Inactivo) — solo en el catálogo
     sim            { periodo, poblacion, pct } del bloque de cálculo
     onSim(fn)      si se indica, Período / Población / % son editables (simulación del catálogo);
                    si no, son de solo lectura (en la NT: su período y su Pob.Esp. calculada)
     ayudaPoblacion tooltip / texto de ayuda de la población
   ════════════════════════════════════════════════════════════════════ */

export const fmtCOP = (n) => '$' + Math.round(Number(n) || 0).toLocaleString('es-CO');
// Frecuencias: sin ceros de relleno ("4" en vez de "4.0000"), hasta 6 decimales
export const fmtFrec = (n) => Number(n || 0).toLocaleString('es-CO', { maximumFractionDigits: 6 });
// El catálogo guarda «MIXTO» (la BD solo admite ese valor)
export const PATOLOGIAS = ['DM', 'HTA', 'MIXTO'];
export const ESTADIOS = ['1y2', '2', '3A', '3B', '4', '5', 'SIN ESTADIO'];
// Agrupadores de servicios (columna F de la plantilla) con su código de capítulo CUPS: al elegir
// la descripción se guarda también el código, para que nunca queden desalineados.
export const AGRUPADORES = [
  { codigo: '89', nombre: 'CONSULTA, MEDICIONES ANATÓMICAS, FISIOLÓGICAS, EXÁMENES MANUALES Y ANATOMOPATOLÓGICOS' },
  { codigo: '88', nombre: 'IMAGENOLOGÍA CON OTRAS TÉCNICAS NO RADIOLÓGICAS' },
  { codigo: '90', nombre: 'LABORATORIO CLÍNICO' },
];
const TODOS = ['patologia', 'estadio', 'codigo_cups', 'activo', 'descripcion', 'desc_agrupador',
  'frec_gpc', 'servicios_habilitados', 'tarifa_referencia'];

/** Avisos del formulario: éxito al guardar (DENTRO del formulario, arriba de los campos) y error. */
export function AvisosForm({ exito, onCerrarExito, error }) {
  return (<>
    {exito && (
      <div className="alert alert-success py-2 d-flex align-items-center" role="status">
        <i className="fas fa-circle-check me-2"></i>{exito}
        <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={onCerrarExito} aria-label="Cerrar"></button>
      </div>)}
    {error && <div className="alert alert-danger py-2"><i className="fas fa-triangle-exclamation me-2"></i>{error}</div>}
  </>);
}

export default function FormServicio({
  servicio, onCampo = null, editables = TODOS, cups = null, mostrarEstado = true,
  sim, onSim = null, ayudaPoblacion = 'Población (J)',
}) {
  const s = servicio || {};
  const ed = (k) => !!onCampo && editables.includes(k);
  const set = (k) => (e) => onCampo(k, e.target.value);

  // Cálculo con la función única (se actualiza al cambiar cualquier entrada)
  const r = calcularServicio({
    periodo: sim.periodo, periodicidad: s.frec_gpc, poblacion: sim.poblacion,
    tarifa: s.tarifa_referencia, serviciosHabilitados: s.servicios_habilitados, pctCumplimiento: sim.pct,
  });
  const simEd = !!onSim;

  return (
    <>
      {/* ── 1. Identificación ── */}
      <div className="sec-label mt-0">Identificación</div>
      <div className="row g-2">
        <div className="col-md-3">{ed('patologia')
          ? <><label className="form-label-xs" htmlFor="svc-pat">Patología *</label>
              <select id="svc-pat" className="form-select form-select-sm" value={s.patologia || ''} onChange={set('patologia')}>
                {!s.patologia && <option value="">— Seleccionar —</option>}
                {PATOLOGIAS.map(x => <option key={x}>{x}</option>)}</select></>
          : <CampoLectura etiqueta="Patología" requerido valor={s.patologia} />}</div>
        <div className="col-md-3">{ed('estadio')
          ? <><label className="form-label-xs" htmlFor="svc-est">Estadio *</label>
              <select id="svc-est" className="form-select form-select-sm" value={s.estadio || ''} onChange={set('estadio')}>
                {!s.estadio && <option value="">— Seleccionar —</option>}
                {ESTADIOS.map(x => <option key={x}>{x}</option>)}</select></>
          : <CampoLectura etiqueta="Estadio" requerido valor={s.estadio} />}</div>
        {/* CUPS: en la NT es un select para elegir el servicio del catálogo (por patología/estadio) */}
        <div className={mostrarEstado ? 'col-md-3' : 'col-md-6'}>{cups
          ? <><label className="form-label-xs" htmlFor="svc-cups">CUPS *</label>
              <select id="svc-cups" className="form-select form-select-sm" value={cups.valor || ''}
                      onChange={e => cups.onChange(e.target.value)} disabled={!cups.opciones.length}>
                <option value="">{cups.opciones.length ? '— Seleccionar —' : '— Sin servicios para esa patología / estadio —'}</option>
                {cups.opciones.map(o => (
                  <option key={o.id} value={o.id} disabled={o.deshabilitado}>
                    {o.codigo_cups} — {o.descripcion}{o.nota ? ` (${o.nota})` : ''}</option>))}
              </select></>
          : ed('codigo_cups')
            ? <><label className="form-label-xs" htmlFor="svc-cups">CUPS *</label>
                <input id="svc-cups" className="form-control form-control-sm" value={s.codigo_cups || ''} onChange={set('codigo_cups')} /></>
            : <CampoLectura etiqueta="CUPS" requerido valor={s.codigo_cups} />}</div>
        {mostrarEstado && (
          <div className="col-md-3">{ed('activo')
            ? <><label className="form-label-xs" htmlFor="svc-act">Estado</label>
                <select id="svc-act" className="form-select form-select-sm" value={s.activo ? '1' : '0'}
                        onChange={e => onCampo('activo', e.target.value === '1')}>
                  <option value="1">Activo</option><option value="0">Inactivo</option></select></>
            : <CampoLectura etiqueta="Estado" valor={s.activo ? 'Activo' : 'Inactivo'} />}</div>)}
        <div className="col-12">{ed('descripcion')
          ? <><label className="form-label-xs" htmlFor="svc-desc">Descripción *</label>
              <input id="svc-desc" className="form-control form-control-sm" value={s.descripcion || ''} onChange={set('descripcion')} /></>
          : <CampoLectura etiqueta="Descripción" requerido valor={s.descripcion} />}</div>
        <div className="col-12">{ed('desc_agrupador')
          ? <><label className="form-label-xs" htmlFor="svc-agrupador">Agrupador (F) *</label>
              {/* Lista cerrada: los 3 agrupadores de la plantilla (se guarda también su código) */}
              <select id="svc-agrupador" className="form-select form-select-sm" value={s.desc_agrupador || ''}
                      onChange={set('desc_agrupador')}>
                <option value="">— Seleccionar —</option>
                {/* Conserva un valor antiguo que no esté en la lista (al editar), para no perderlo en silencio */}
                {s.desc_agrupador && !AGRUPADORES.some(a => a.nombre === s.desc_agrupador) &&
                  <option value={s.desc_agrupador}>{s.desc_agrupador}</option>}
                {AGRUPADORES.map(a => <option key={a.codigo} value={a.nombre}>{a.nombre}</option>)}
              </select></>
          : <CampoLectura etiqueta="Agrupador (F)" requerido valor={s.desc_agrupador} />}</div>
      </div>

      {/* ── 2. Datos del servicio que se GUARDAN (entradas) ── */}
      <div className="sec-label">Frecuencia y tarifa</div>
      <div className="row g-2">
        <div className="col-md-4">{ed('frec_gpc')
          ? <><label className="form-label-xs" htmlFor="svc-gpc">Frec. según GPC (G) *</label>
              {/* Periodicidad: define la frecuencia anual (PERIODO ÷ meses del ciclo) */}
              <select id="svc-gpc" className="form-select form-select-sm" value={s.frec_gpc || ''} onChange={set('frec_gpc')}>
                {!PERIODICIDADES.includes(s.frec_gpc) && !esUnicaVez(s.frec_gpc) && <option value="">— Seleccionar —</option>}
                {PERIODICIDADES.map(p => <option key={p} value={p}>{ETIQUETA_PERIODICIDAD[p] || p}</option>)}
                {/* Control de seguimiento del catálogo («A LOS 3 MESES DE LA PRIMERA»…): se conserva
                    su texto y se calcula como ÚNICA VEZ */}
                {esUnicaVez(s.frec_gpc) && !PERIODICIDADES.includes(s.frec_gpc) &&
                  <option value={s.frec_gpc}>{s.frec_gpc} (única vez)</option>}
              </select></>
          : <CampoLectura etiqueta="Frec. según GPC (G)" requerido
                          valor={s.frec_gpc ? (ETIQUETA_PERIODICIDAD[s.frec_gpc] || s.frec_gpc) : ''} />}</div>
        <div className="col-md-4">{ed('servicios_habilitados')
          ? <><label className="form-label-xs" htmlFor="svc-hab">Servicios habilitados (C) *</label>
              <input id="svc-hab" type="number" min={0} step={1} className="form-control form-control-sm"
                     value={s.servicios_habilitados ?? ''} onChange={set('servicios_habilitados')} /></>
          : <CampoLectura etiqueta="Servicios habilitados (C)" requerido valor={s.servicios_habilitados} />}</div>
        <div className="col-md-4">{ed('tarifa_referencia')
          ? <><label className="form-label-xs" htmlFor="svc-tarifa">Tarifa de referencia (M) *</label>
              <input id="svc-tarifa" type="number" min={0} className="form-control form-control-sm"
                     value={s.tarifa_referencia ?? ''} onChange={set('tarifa_referencia')} />
              <small className="text-muted" style={{ fontSize: '.66rem' }}>{fmtCOP(s.tarifa_referencia)}</small></>
          : <CampoLectura etiqueta="Tarifa de referencia (M)" requerido
                          valor={s.tarifa_referencia != null && s.tarifa_referencia !== '' ? fmtCOP(s.tarifa_referencia) : ''} />}</div>
      </div>

      {/* ── 3. Cálculo con las fórmulas de la plantilla (función única calcularServicio) ──
          En el catálogo, Período, Población y % son de SIMULACIÓN (en cada NT se usan los suyos);
          en la NT son los de la NT (solo lectura). Los valores calculados son siempre de solo lectura. */}
      <div className="sec-label">Cálculo según la plantilla</div>
      <div className="row g-2 align-items-end">
        <div className="col-md-4">{simEd
          ? <><label className="form-label-xs" htmlFor="sim-periodo">Período de la NT (meses)</label>
              <select id="sim-periodo" className="form-select form-select-sm" value={sim.periodo}
                      onChange={e => onSim(x => ({ ...x, periodo: Number(e.target.value) }))}>
                {Array.from({ length: 12 }, (_, i) => i + 1).map(m => <option key={m} value={m}>{m}</option>)}
              </select></>
          : <CampoLectura etiqueta="Período de la NT (meses)" valor={sim.periodo} />}</div>
        <div className="col-md-4">{simEd
          ? <><label className="form-label-xs" htmlFor="sim-pob">Población (J)</label>
              <input id="sim-pob" type="number" min={0} step={1} className="form-control form-control-sm" value={sim.poblacion}
                     onChange={e => onSim(x => ({ ...x, poblacion: e.target.value }))} /></>
          : <CampoLectura etiqueta="Pob. esperada (J)" valor={sim.poblacion} vacio="Elija el servicio…"
                          title={ayudaPoblacion} />}</div>
        <div className="col-md-4">{simEd
          ? <><label className="form-label-xs" htmlFor="sim-pct">% cumplimiento anual</label>
              <input id="sim-pct" type="number" min={0} max={100} step="any" className="form-control form-control-sm" value={sim.pct}
                     onChange={e => onSim(x => ({ ...x, pct: e.target.value }))} /></>
          : <CampoLectura etiqueta="% cumplimiento anual" valor={sim.pct} />}</div>
      </div>
      <div className="row g-2 mt-1">
        <div className="col-6 col-md-2"><CampoLectura etiqueta="Frec. anual (H)" valor={fmtFrec(r.frec_anual)}
          title="PERIODO ÷ meses del ciclo (ANUAL = 1)" /></div>
        <div className="col-6 col-md-2"><CampoLectura etiqueta="Frec. mensual (I)" valor={fmtFrec(r.frec_mensual)}
          title="Frec. anual ÷ PERIODO" /></div>
        <div className="col-6 col-md-2"><CampoLectura etiqueta="Cumpl. anual (K)" valor={fmtFrec(r.cumplimiento_anual)}
          title="Población × Frec. anual × %" /></div>
        <div className="col-6 col-md-2"><CampoLectura etiqueta="Cumpl. mensual (L)" valor={fmtFrec(r.cumplimiento_mensual)}
          title="Población × Frec. mensual" /></div>
        {/* N = M × L × C, igual que el Excel; es lo que suma al valor de la NT */}
        <div className="col-12 col-md-4"><CampoLectura etiqueta="Costo total (N)" valor={fmtCOP(r.costo_total)}
          title="Tarifa × Cumpl. mensual × Servicios habilitados (Excel =M*L*C)" /></div>
      </div>
    </>
  );
}
