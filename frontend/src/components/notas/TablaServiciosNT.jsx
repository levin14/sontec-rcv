import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  listarServiciosNT, agregarServicioNT, catalogoServicios, poblacionServicioNT, actualizarTarifasCatalogoNT,
} from '../../api/notas';
// Formulario ÚNICO de servicio (el mismo de «Nuevo servicio» de Modificar Tecnologías)
import FormServicio, { AvisosForm } from '../FormServicio';
import ModalAsignarTarifa from './ModalAsignarTarifa';
// Cálculo ÚNICO de servicios (fórmulas de la Plantilla 2027 V2, hoja NT_RCV)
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

// Columnas y orden de la hoja NT_RCV de la Plantilla 2027 V2 (A–O), SIN C (Servicios habilitados),
// D (Sexo) ni E (Agrupador): no se muestran en la tabla (el sexo sigue usándose para la Pob.Susc.).
// [encabezado, ancho, clase del encabezado, título completo (tooltip)]
const COLUMNAS = [
  ['PAT', 64, '', 'A · Patología'], ['ESTADIO', 92, '', 'B · Estadio'],
  ['Desc. agrupador', 190, '', 'F · Descripción del agrupador'],
  ['CUPS', 82, '', 'G · Código CUPS'], ['Descripción del servicio', 280, '', 'H · Descripción del servicio'],
  ['Pob.Susc.', 84, 'text-end', 'I · Población susceptible'], ['Periodicidad', 120, '', 'J · Periodicidad'],
  ['Frec.Uso', 76, 'text-end', 'K · Frecuencia de uso = MIN(Período; REDONDEAR.MAS(Período / divisor))'],
  ['Interv.Anual', 96, 'text-end', 'L · N° de intervenciones a realizar anual = K × I'],
  ['Interv.Mes', 92, 'text-end', 'M · N° de intervenciones a realizar mensual = L / Período'],
  ['Valor unit.', 104, 'text-end', 'N · Valor unitario (tarifa del catálogo por CUPS)'],
  ['Valor total', 120, 'text-end', 'O · Valor total = N × L (suma al valor de la NT)'],
];
const ANCHO_TOTAL = COLUMNAS.reduce((a, [, w]) => a + w, 0);
const ANCHO_ACC = 104;   // columna de acciones (cuando la tabla es editable)

/**
 * Tabla "Servicios y Tecnologías" COMPARTIDA (solo presentación): filtros + tabla con las columnas
 * de la plantilla. La usan las TRES vistas para que se vean y se comporten igual:
 *   · Nueva Nota Técnica RCV (servicios en memoria, aún sin guardar)       → FormNota
 *   · Editar NT (Proyección) y Concertación (servicios guardados de la NT) → TablaServiciosNT
 *
 * filas:    servicios { id, patologia, estadio, servicios_habilitados, sexo, agrupador, desc_agrupador,
 *           codigo_cups, descripcion, poblacion_esperada, frec_gpc, tarifa }
 * calc:     columnas calculadas de cada fila con la función única (mismo orden que `filas`)
 * periodo:  PERIODO en meses (para la frecuencia de uso y las intervenciones mensuales)
 *           Tarifa y Pob.Esp. son SIEMPRE texto (solo lectura) en Nueva NT, Editar NT y
 *           Concertación. En Concertación la tarifa se cambia con «Asignar tarifa» (modal).
 * acciones(fila): botones de la columna «Acc.» (si no se indica, la columna no aparece)
 * eliminados: ids de filas marcadas para eliminar (pendientes de «Guardar»): se ven tachadas
 * barra:    botones extra a la derecha de los filtros · cargando / vacio: estados de la tabla
 */
export function TablaServicios({ filas, calc, periodo, acciones = null, barra = null,
                                 cargando = false, vacio = 'Sin servicios.', eliminados = null }) {
  const [fPat, setFPat] = useState('');
  const [fEst, setFEst] = useState('');     // filtro por ESTADIO
  const [fCups, setFCups] = useState('');   // filtro por código CUPS
  const [fGpc, setFGpc] = useState('');     // filtro por periodicidad
  const [fQ, setFQ] = useState('');

  // Opciones de los filtros: valores presentes en los servicios
  const estadios = ordenarEstadios(filas.map(s => s.estadio));
  const frecuencias = [...new Set(filas.map(s => s.frec_gpc).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es'));

  // Filtro local (patología, estadio, CUPS, periodicidad y búsqueda); «MIXTOS» antiguo = MIXTO
  const vis = filas.map((s, i) => ({ ...s, _i: i })).filter(s =>
    (!fPat || (s.patologia || '').toUpperCase().replace(/^MIXTOS$/, 'MIXTO') === fPat) &&
    (!fEst || (s.estadio || '') === fEst) &&
    (!fCups || (s.codigo_cups || '').toLowerCase().includes(fCups.trim().toLowerCase())) &&
    (!fGpc || (s.frec_gpc || '') === fGpc) &&
    (!fQ || (s.codigo_cups || '').toLowerCase().includes(fQ.toLowerCase())
         || (s.descripcion || '').toLowerCase().includes(fQ.toLowerCase())));
  const limpiar = () => { setFPat(''); setFEst(''); setFCups(''); setFGpc(''); setFQ(''); };
  const conAcc = !!acciones;
  const nCols = COLUMNAS.length + (conAcc ? 1 : 0);

  return (
    <div>
      <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
        <select className="form-select form-select-sm w-auto" value={fPat} onChange={e => setFPat(e.target.value)}>
          <option value="">Todas las patologías</option>
          <option value="DM">DM</option><option value="HTA">HTA</option><option value="MIXTO">MIXTO</option>
        </select>
        {/* Filtros por ESTADIO, CUPS y periodicidad (a la derecha de la patología) */}
        <select className="form-select form-select-sm w-auto" value={fEst} onChange={e => setFEst(e.target.value)} aria-label="Estadio">
          <option value="">Estadio: todos</option>
          {estadios.map(e => <option key={e} value={e}>{e}</option>)}
        </select>
        <input className="form-control form-control-sm" placeholder="CUPS" style={{ width: 110 }}
               value={fCups} onChange={e => setFCups(e.target.value)} aria-label="Código CUPS" />
        <select className="form-select form-select-sm w-auto" value={fGpc} onChange={e => setFGpc(e.target.value)} aria-label="Periodicidad">
          <option value="">Periodicidad: todas</option>
          {frecuencias.map(g => <option key={g} value={g}>{g}</option>)}
        </select>
        <input className="form-control form-control-sm" placeholder="🔍 CUPS o descripción…"
               style={{ maxWidth: 220 }} value={fQ} onChange={e => setFQ(e.target.value)} />
        <button className="btn btn-xs btn-outline-secondary" onClick={limpiar}>Limpiar</button>
        {barra}
        <span className="ms-auto small text-muted">{vis.length} filas</span>
      </div>

      {/* Tabla ESTABLE al filtrar: table-layout fijo con anchos por columna (<colgroup>) y
          contenedor de alto fijo. Así no cambia de ancho, de alto ni "salta" según las filas visibles. */}
      <div className="tbl-scroll" style={{ height: 460 }}>
        <table className="table table-hover s-tbl tabla-fija mb-0" style={{ width: ANCHO_TOTAL + (conAcc ? ANCHO_ACC : 0) }}>
          <colgroup>
            {COLUMNAS.map(([, w], i) => <col key={i} style={{ width: w }} />)}
            {conAcc && <col style={{ width: ANCHO_ACC }} />}
          </colgroup>
          <thead><tr>
            {COLUMNAS.map(([t, , cls, titulo], i) => <th key={i} className={cls} title={titulo}>{t}</th>)}
            {conAcc && <th>Acc.</th>}
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={nCols} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && vis.length === 0 && (
              <tr><td colSpan={nCols} className="text-center py-4 text-muted">
                {filas.length > 0 ? 'Ningún servicio coincide con los filtros.' : vacio}</td></tr>)}
            {vis.map(s => {
              const bc = s.patologia === 'DM' ? '#2980b9' : s.patologia === 'HTA' ? '#c0392b' : '#8e44ad';
              // Columnas de la V2 calculadas con la función única (K, L, M y O)
              const r = calc[s._i] || {};
              // Fila marcada para eliminar (pendiente hasta «Guardar»): tachada y atenuada
              const tachada = eliminados?.includes(s.id);
              return (
                <tr key={s.id} style={tachada ? { opacity: .45, textDecoration: 'line-through' } : undefined}
                    title={tachada ? 'Fuera de la NT: se elimina / excluye al guardar, o ya excluida en Concertación' : undefined}>
                  <td><span className="badge" style={{ background: bc }}>{s.patologia}</span></td>
                  <td><span className="badge bg-secondary" style={{ fontSize: '.65rem' }}>{s.estadio}</span></td>
                  {/* (Se quitaron Serv.Hab., SEXO y Agrup.) */}
                  {/* Textos largos en una línea con "…" (el completo en el tooltip): no alteran el ancho */}
                  <td className="celda-corta" style={{ fontSize: '.65rem' }} title={s.desc_agrupador || ''}>{s.desc_agrupador || ''}</td>
                  <td><code style={{ fontSize: '.67rem' }}>{s.codigo_cups}</code></td>
                  <td className="celda-corta" style={{ fontSize: '.67rem' }} title={s.descripcion}>{s.descripcion}</td>
                  {/* Población susceptible: SIEMPRE solo lectura (calculada por patología, estadio y sexo) */}
                  <td className="text-end tabular" title="Población susceptible (calculada)">{num(s.poblacion_esperada, 0)}</td>
                  <td><span className="badge bg-light text-dark border celda-corta" style={{ fontSize: '.64rem', maxWidth: '100%' }}
                            title={s.frec_gpc || ''}>{s.frec_gpc || '—'}</span></td>
                  <td className="text-end tabular">{num(r.frecuencia_uso, 0)}</td>
                  <td className="text-end tabular">{num(r.intervenciones_anual, 0)}</td>
                  <td className="text-end tabular">{num(r.intervenciones_mensual, 2)}</td>
                  {/* Valor unitario: solo lectura (texto) en todos los módulos */}
                  <td className="text-end tabular">{cop(s.tarifa)}</td>
                  <td className="text-end tabular" style={{ fontWeight: 600, color: r.valor_total > 0 ? '#155724' : '#6c757d' }}
                      title="Valor unitario × intervenciones anuales (suma al total de la NT)">{cop(r.valor_total)}</td>
                  {conAcc && <td className="text-nowrap">{acciones(s)}</td>}
                </tr>);
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/**
 * Tabla "Servicios y Tecnologías" de una NT (modo edición).
 * Permite agregar (desde catálogo) y eliminar; tras cada cambio informa el resumen de
 * costos al padre (onResumen). Valor unitario y población son SOLO LECTURA (texto), igual que en
 * Nueva NT RCV y Concertación; en Concertación la tarifa se cambia con "Asignar tarifa".
 *
 * enConcertacion (vista de Contrataciones): en lugar de "Agregar tecnología" se
 * muestra "Asignar tarifa", que aplica una tarifa a TODAS las filas con el mismo CUPS.
 *
 * periodo: meses con que se calculan las columnas (en Concertación, el período que se está
 *   simulando con «Calcular»); si no se indica, el período guardado de la NT.
 * onTotalServicios(total): total de servicios de la NT = Σ «Valor total» de las filas (como el
 *   =SUM(O…) de la V2), con la función única calcularServicio, para el Resumen NT. No cuenta las
 *   filas marcadas para eliminar.
 * eliminados / onEliminar(id) / onRestaurar(id): filas marcadas PENDIENTES (tachadas, con «Deshacer»).
 *   · Editar NT (Proyección): se BORRAN al pulsar «Guardar» de la NT.
 *   · Concertación: se EXCLUYEN al pulsar «Guardar ajustes» (solo en Concertación: la versión de
 *     Proyección no cambia y, si la NT se devuelve, vuelven todas).
 * restaurar / onRestaurarExcluido(id, si): Concertación. Filas YA excluidas (s.excluido_concertacion)
 *   que se marcan para volver a incluir al «Guardar ajustes».
 */
export default function TablaServiciosNT({ idNt, editable = true, onResumen, enConcertacion = false,
                                           periodo, onTotalServicios, eliminados = [], onEliminar, onRestaurar,
                                           restaurar = [], onRestaurarExcluido }) {
  const [items, setItems] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');
  const [modal, setModal] = useState(false);
  const [tarifaCups, setTarifaCups] = useState(null);   // null | '' (elegir CUPS) | código CUPS preseleccionado
  const [aviso, setAviso] = useState('');
  const [periodoNt, setPeriodoNt] = useState(12);     // período guardado de la NT (lo envía el backend)
  const [actualizando, setActualizando] = useState(false);   // «Actualizar valores unitarios del catálogo»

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

  // (Se quitaron guardarFila y setFila: ya no hay edición en línea de la tarifa en Editar NT)
  // (Se quitó «borrar» inmediato: la eliminación queda pendiente y la persiste «Guardar» de la NT)
  // Columnas calculadas de cada fila con la función ÚNICA, con la tarifa y la Pob.Esp. guardadas
  // (las que se muestran), para el período indicado (o el de la NT). Se recalculan al recargar las
  // filas (agregar, eliminar, asignar tarifa) o al cambiar el período en Concertación.
  const periodoCalc = Number(periodo) || periodoNt;
  const calc = useMemo(() => items.map(s => calcularServicio({
    periodo: periodoCalc, periodicidad: s.frec_gpc, poblacion: s.poblacion_esperada, valorUnitario: s.tarifa,
  })), [items, periodoCalc]);
  // Filas FUERA de la versión vigente: excluidas en Concertación (y no marcadas para restaurar) o
  // marcadas como pendientes de eliminar / excluir. Se ven tachadas y no suman.
  const idsFuera = useMemo(() => items.filter(s =>
    (s.excluido_concertacion && !restaurar.includes(s.id)) || eliminados.includes(s.id)).map(s => s.id),
  [items, eliminados, restaurar]);
  // Σ Valor total de las filas vigentes = total de servicios de la NT (cuadra con la columna)
  const totalServicios = useMemo(() => calc.reduce(
    (a, r, i) => a + (idsFuera.includes(items[i]?.id) ? 0 : r.valor_total), 0), [calc, items, idsFuera]);
  // Filas vigentes con VALOR UNITARIO $0: suman 0 (O = N × L). Se informan para que el Resumen NT
  // explique por qué el valor puede quedar bajo (tarifa sin asignar para ese CUPS).
  const sinTarifa = useMemo(() => items.filter(s => !idsFuera.includes(s.id) && !(Number(s.tarifa) > 0)).length,
    [items, idsFuera]);
  // Total + conteo de filas: vigentes (suman) y fuera (excluidas / marcadas), para el Resumen NT
  useEffect(() => {
    if (items.length) onTotalServicios?.(totalServicios, { vigentes: items.length - idsFuera.length, fuera: idsFuera.length, sinTarifa });
  }, [totalServicios, items.length, idsFuera.length, sinTarifa, onTotalServicios]);

  // «Actualizar valores unitarios del catálogo» (solo ① Proyección: en proyección o devuelta): el VALOR
  // UNITARIO de cada servicio pasa a ser la tarifa actual del catálogo y se recalculan los totales.
  // Enviada, concertada o evaluada la NT conserva sus valores (el catálogo no la cambia).
  async function actualizarTarifas() {
    if (!window.confirm('El VALOR UNITARIO de todos los servicios de la NT se reemplazará por la tarifa '
      + 'actual del catálogo (Modificar Tecnologías) y se recalcularán los totales.\n\nSi la NT tiene tarifas '
      + 'cargadas con «Actualizar tarifas» (Modificar Tecnologías), se reemplazarán por las del catálogo.'
      + '\n\n¿Desea continuar?')) return;
    setActualizando(true); setError('');
    try {
      const r = await actualizarTarifasCatalogoNT(idNt);
      if (!r.success) { setError(r.message); return; }
      const d = r.data;
      onResumen?.({ valor_total_servicios: d.valor_total_servicios,
                    valor_total_medicamentos: d.valor_total_medicamentos, valor_total: d.valor_total });
      cargar();
      setAviso(d.filas_actualizadas
        ? `Valores unitarios actualizados desde el catálogo: ${d.filas_actualizadas} fila(s).`
        : 'Los valores unitarios ya son los del catálogo: no hubo cambios.');
    } catch (e) { setError(e.response?.data?.message || e.message); }
    finally { setActualizando(false); }
  }

  // Sin edición en línea (igual que Nueva NT RCV y Concertación): Tarifa y Pob.Esp. son texto.
  // Pob.Esp. es calculada (población según patología/estadio); la tarifa solo se cambia en
  // Concertación con "Asignar tarifa".

  return (
    <div>
      {aviso && (
        <div className="alert alert-success py-2 d-flex align-items-center">
          <i className="fas fa-circle-check me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}
      {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
        <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

      <TablaServicios
        filas={items} calc={calc} periodo={periodoCalc} cargando={cargando} eliminados={idsFuera}
        vacio={enConcertacion ? 'Sin servicios.' : 'Sin servicios. Usa “Agregar tecnología”.'}
        barra={<>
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
          {editable && !enConcertacion && (
            <button className="btn btn-xs btn-outline-primary" onClick={actualizarTarifas} disabled={actualizando}
                    title="VALOR UNITARIO de los servicios = tarifa actual del catálogo (solo en proyección o devuelta)">
              <i className={`fas fa-${actualizando ? 'spinner fa-spin' : 'rotate'} me-1`}></i>
              Actualizar valores unitarios del catálogo
            </button>)}
        </>}
        acciones={editable ? (s) => (<>
          {/* Contrataciones: asignar tarifa tomando el CUPS de esta fila */}
          {enConcertacion && (
            <button className="btn btn-xs btn-outline-primary me-1" title={`Asignar tarifa a todas las filas del CUPS ${s.codigo_cups}`}
                    onClick={() => setTarifaCups(s.codigo_cups)}>
              <i className="fas fa-tags"></i></button>)}
          {/* (Se quitó «Guardar» de la fila: ya no hay campos editables en la tabla) */}
          {/* Proyección: Eliminar MARCA la fila (se borra al «Guardar»).
              Concertación: Excluir MARCA la fila (se excluye al «Guardar ajustes», SOLO en Concertación);
              una fila ya excluida se puede «Restaurar». Deshacer quita la marca pendiente. */}
          <AccionFila s={s} enConcertacion={enConcertacion} eliminados={eliminados} restaurar={restaurar}
                      onEliminar={onEliminar} onRestaurar={onRestaurar} onRestaurarExcluido={onRestaurarExcluido} />
        </>) : null} />

      {/* El modal queda abierto tras agregar (mensaje de éxito dentro del formulario); la tabla de
          fondo se recarga. idsEnNT: servicios que ya están en la NT (no se pueden repetir). */}
      {modal && <ModalAgregarServicio idNt={idNt} periodo={periodoNt}
                   idsEnNT={items.map(i => i.id_catalogo)} onCerrar={() => setModal(false)}
                   onAgregado={(res) => { onResumen?.(res); cargar(); }} />}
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
/**
 * Botón de la columna «Acc.» para quitar / devolver una fila (servicios y medicamentos):
 *   · fila ya excluida en Concertación → «Restaurar» (o «Deshacer» si ya está marcada para restaurar)
 *   · fila marcada pendiente → «Deshacer»
 *   · fila vigente → Eliminar (Proyección) / Excluir en Concertación (Concertación)
 */
export function AccionFila({ s, enConcertacion, eliminados, restaurar, onEliminar, onRestaurar, onRestaurarExcluido }) {
  if (s.excluido_concertacion) {
    return restaurar.includes(s.id)
      ? <button className="btn btn-xs btn-outline-secondary" title="Deshacer: mantener excluida"
                onClick={() => onRestaurarExcluido?.(s.id, false)}><i className="fas fa-rotate-left"></i></button>
      : <button className="btn btn-xs btn-outline-success" title="Restaurar en Concertación (se aplica al Guardar ajustes)"
                onClick={() => onRestaurarExcluido?.(s.id, true)}><i className="fas fa-trash-arrow-up"></i></button>;
  }
  if (eliminados.includes(s.id)) {
    return <button className="btn btn-xs btn-outline-secondary" title={enConcertacion ? 'Deshacer: no excluir' : 'Deshacer: no eliminar'}
                   onClick={() => onRestaurar?.(s.id)}><i className="fas fa-rotate-left"></i></button>;
  }
  return <button className="btn btn-xs btn-outline-danger"
                 title={enConcertacion ? 'Excluir en Concertación (se aplica al Guardar ajustes; no afecta Proyección)'
                                       : 'Eliminar (se aplica al Guardar)'}
                 onClick={() => onEliminar?.(s.id)}><i className="fas fa-trash"></i></button>;
}

/**
 * «Agregar Servicio / Tecnología» (Editar NT): MISMO formulario que «Nuevo servicio» de Modificar
 * Tecnologías (FormServicio: campos, orden, cálculo y diseño). Diferencia: el destino. Aquí se ELIGE
 * un servicio del catálogo (Patología → Estadio → CUPS) y se agrega a ESTA NT; el resto de campos
 * vienen del catálogo y son de solo lectura (igual que en la tabla: la tarifa no se edita en la NT).
 * Pob.Esp. (J) = población de la NT con esa patología y estadio (misma regla que Nueva NT), y el
 * período es el de la NT. El cálculo usa la función única calcularServicio.
 */
function ModalAgregarServicio({ idNt, periodo, idsEnNT, onCerrar, onAgregado }) {
  const [pat, setPat] = useState('DM');
  const [est, setEst] = useState('1y2');
  const [opciones, setOpciones] = useState([]);     // servicios activos del catálogo con esa patología/estadio
  const [idSel, setIdSel] = useState('');
  const [pob, setPob] = useState(null);             // { poblacion_esperada, tarifa, ya_en_nt } del backend
  const [agregados, setAgregados] = useState([]);   // agregados en esta apertura del formulario
  const [msg, setMsg] = useState('');
  const [exito, setExito] = useState('');
  const [guardando, setGuardando] = useState(false);

  // Catálogo filtrado por patología y estadio (todos los activos: antes se cargaban solo 300 de 564)
  useEffect(() => {
    let vigente = true;
    setOpciones([]); setIdSel(''); setPob(null);
    catalogoServicios({ patologia: pat, estadio: est, activo: '1', por_pagina: 500 })
      .then(r => { if (vigente && r.success) setOpciones(r.data.data || []); })
      .catch(e => vigente && setMsg(e.response?.data?.message || e.message));
    return () => { vigente = false; };
  }, [pat, est]);

  // Al elegir el servicio: Pob.Esp. calculada con la población de la NT (backend, regla única)
  useEffect(() => {
    if (!idSel) { setPob(null); return; }
    let vigente = true;
    poblacionServicioNT(idNt, idSel)
      .then(r => { if (vigente) { if (r.success) setPob(r.data); else setMsg(r.message); } })
      .catch(e => vigente && setMsg(e.response?.data?.message || e.message));
    return () => { vigente = false; };
  }, [idNt, idSel]);

  const enNT = new Set([...(idsEnNT || []), ...agregados].map(Number));
  const elegido = opciones.find(o => String(o.id) === String(idSel));
  // Lo que muestra el formulario: el servicio del catálogo elegido (o solo patología/estadio)
  const servicio = elegido || { patologia: pat, estadio: est };
  const yaEnNT = !!elegido && enNT.has(Number(elegido.id));

  // Patología / Estadio: filtran el catálogo; los demás campos son de solo lectura
  function onCampo(k, v) {
    setMsg(''); setExito('');
    if (k === 'patologia') setPat(v);
    if (k === 'estadio') setEst(v);
  }
  function onCups(id) { setMsg(''); setExito(''); setIdSel(id); }

  // Validaciones (mismo estilo que el catálogo): obligatorios y que no esté ya en la NT
  function validar() {
    const faltan = [['patologia', 'Patología', pat], ['estadio', 'Estadio', est], ['cups', 'CUPS', idSel]]
      .filter(([, , v]) => !String(v || '').trim()).map(([, t]) => t);
    if (faltan.length) return `Complete: ${faltan.join(', ')}.`;
    if (yaEnNT) return `El servicio ${elegido.codigo_cups} ya está en esta NT.`;
    if (!pob) return 'Espere el cálculo de la población esperada.';
    return '';
  }

  async function guardar() {
    const err = validar();
    if (err) { setMsg(err); return; }
    setMsg(''); setExito(''); setGuardando(true);
    try {
      // Sin población ni tarifa: el backend usa la Pob.Esp. calculada y la tarifa del catálogo
      const r = await agregarServicioNT(idNt, { id_catalogo: Number(idSel) });
      if (r.success) {
        setAgregados(a => [...a, Number(idSel)]);
        setExito(`Servicio ${elegido.codigo_cups} agregado a la NT.`);   // dentro del formulario
        onAgregado(r.data);                                               // recarga la tabla de fondo
      } else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setGuardando(false); }
  }

  // No se cierra al hacer clic afuera; si eligió un servicio sin agregarlo, pide confirmación
  function cerrar() {
    if (idSel && !yaEnNT && !window.confirm('Hay cambios sin guardar. ¿Cerrar y descartarlos?')) return;
    onCerrar();
  }

  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 780 }} role="dialog" aria-modal="true">
        <div className="modal-sontec-head">
          <div style={{ minWidth: 0 }}>
            <strong><i className="fas fa-stethoscope me-2"></i>Agregar Servicio / Tecnología</strong>
            {elegido && <div className="text-muted mt-1" style={{ fontSize: '.8rem' }}>
              <code>{elegido.codigo_cups}</code> · ID catálogo {elegido.id}</div>}
          </div>
          <button className="btn-close" onClick={cerrar} aria-label="Cerrar"></button>
        </div>
        <div className="modal-sontec-body">
          <AvisosForm exito={exito} onCerrarExito={() => setExito('')} error={msg} />
          <FormServicio
            servicio={servicio} onCampo={onCampo} editables={['patologia', 'estadio']} mostrarEstado={false}
            cups={{
              valor: idSel, onChange: onCups,
              opciones: opciones.map(o => ({ ...o, deshabilitado: enNT.has(Number(o.id)),
                                              nota: enNT.has(Number(o.id)) ? 'ya en la NT' : '' })),
            }}
            sim={{ periodo, poblacion: pob ? pob.poblacion_esperada : null }}
            ayudaPoblacion="Población de la NT con esta patología, estadio y sexo (misma regla que Nueva NT)" />
        </div>
        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={cerrar}>Cancelar</button>
          <button className="btn btn-sm btn-success" onClick={guardar} disabled={guardando || yaEnNT}>
            <i className={`fas ${guardando ? 'fa-spinner fa-spin' : 'fa-floppy-disk'} me-1`}></i>Guardar</button>
        </div>
      </div>
    </div>
  );
}
