import { useState, useEffect, useRef } from 'react';
import { descargarPlantillaTarifas, procesarTarifas, descargarResultadoTarifas } from '../../api/catalogos';
// Barra de avance y utilidades del reporte: las mismas de la Carga de Bases de Población
import { BarraAvanceCarga, ESTADO_PASO, MAX_FILAS_TABLA, AvisoRecorte } from '../carga/AvanceCarga';
import { ANIO_INICIAL, ANIOS_NT } from '../FiltroAnio';
import { guardarExcel } from '../../utils/descargaExcel';

// Tipos de tarifa: CUPS → VALOR UNITARIO de los servicios; CUMS → COSTO UNITARIO de los medicamentos
const TIPOS = {
  cups: { nombre: 'Tarifas CUPS', codigo: 'CUPS', valor: 'valor unitario', hoja: 'TARIFAS_CUPS', col: 'codigo_cups',
          archivo: 'plantilla_tarifas_cups.xlsx' },
  cums: { nombre: 'Tarifas CUMS', codigo: 'CUMS', valor: 'costo unitario', hoja: 'TARIFAS_CUMS', col: 'codigo_cums',
          archivo: 'plantilla_tarifas_cums.xlsx' },
};
// Marcas de la barra: Validar = 3 pasos; Aplicar = 3 pasos + la actualización de las NT
const MARCAS_VALIDAR = [
  { paso: 1, titulo: 'Paso 1', detalle: 'Estructura' },
  { paso: 2, titulo: 'Paso 2', detalle: 'Datos' },
  { paso: 3, titulo: 'Paso 3', detalle: 'Cruce con la BD' },
];
const MARCAS_APLICAR = [...MARCAS_VALIDAR, { paso: 4, titulo: 'Aplicar', detalle: 'NT', icono: 'fa-file-invoice-dollar' }];

// Año de las tarifas que se cargan (referencia: se guarda en la carga y la auditoría; NO filtra las NT)
const ANIO_TARIFA_INICIAL = '2026';
const ANIOS_TARIFA = Array.from({ length: 2035 - 2025 + 1 }, (_, i) => String(2025 + i));

const num = (n) => Number(n || 0).toLocaleString('es-CO');
// Valores en pesos con sus decimales si los tiene (el costo CUMS admite hasta 4)
const cop = (n) => (n === null || n === undefined ? '—' : '$' + Number(n).toLocaleString('es-CO', { maximumFractionDigits: 4 }));
const difCop = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + cop(Math.abs(n || 0));

/**
 * Pestaña «Actualizar tarifas» de Modificar Tecnologías: asigna desde un Excel el VALOR UNITARIO de los
 * servicios (por CUPS) o el COSTO UNITARIO de los medicamentos (por CUMS) de las NT ya generadas de cada
 * prestador, en la vigencia NT elegida. El cruce es SOLO por código de habilitación + código (CUPS / CUMS);
 * departamento, municipio, NIT y prestador son referencia (si no coinciden, advertencia). «Año de la
 * tarifa» es solo referencia (no filtra las NT). «Validar» revisa el archivo en 3 pasos y muestra el
 * resumen SIN guardar; «Aplicar» (habilitado tras una validación sin errores) vuelve a validar y
 * actualiza las NT.
 */
export default function ActualizarTarifas() {
  const [tipo, setTipo] = useState('cups');
  const [anio, setAnio] = useState(ANIO_INICIAL);                  // vigencia de las NT (filtra)
  const [anioTarifa, setAnioTarifa] = useState(ANIO_TARIFA_INICIAL); // año de la tarifa (referencia)
  const [file, setFile] = useState(null);
  const [proceso, setProceso] = useState(null);          // 'validar' | 'aplicar' mientras corre
  const [avance, setAvance] = useState(null);
  const [resultado, setResultado] = useState(null);      // data del evento final + _mensaje
  const [msg, setMsg] = useState('');
  const enCurso = useRef(false);                         // candado contra el doble clic

  // Otro tipo, año o archivo: se descarta la validación anterior (Aplicar exige validar de nuevo)
  useEffect(() => { setResultado(null); setAvance(null); setMsg(''); }, [tipo, anio, anioTarifa, file]);

  const t = TIPOS[tipo];
  const ocupado = !!proceso;
  const puedeAplicar = !ocupado && resultado?.modo === 'validar' && resultado.validado && resultado.resumen?.items > 0;

  async function plantilla() {
    try { guardarExcel(await descargarPlantillaTarifas(tipo), t.archivo); }
    catch (e) { setMsg('No se pudo descargar la plantilla: ' + (e.message || '')); }
  }

  async function ejecutar(modo) {
    if (!file) { setMsg('Seleccione el archivo Excel (.xlsx) diligenciado con la plantilla.'); return; }
    if (enCurso.current) return;
    enCurso.current = true;
    setProceso(modo); setMsg('');
    if (modo === 'validar') setResultado(null);
    setAvance({ fase: 'subida', subida: 0, paso: 0, porcentaje: 0, estado: 'corriendo', mensaje: 'Enviando el archivo…' });
    try {
      const r = await procesarTarifas(tipo, anio, anioTarifa, modo, file, {
        onSubida: (p) => setAvance(a => (a?.fase === 'subida'
          ? { ...a, subida: p, mensaje: p < 100 ? `Enviando el archivo… ${p} %` : 'Archivo enviado. Iniciando la validación…' }
          : a)),
        onAvance: (d) => setAvance(a => ({ ...a, fase: 'proceso', paso: d.paso, porcentaje: d.porcentaje, mensaje: d.mensaje })),
      });
      const d = r.data;
      if (d?.tipo === 'resultado') {
        const ok = d.validado && (modo === 'validar' || d.aplicado);
        setResultado({ ...d, _mensaje: r.message });
        setAvance(a => ({ ...a, fase: 'fin', estado: ok ? 'ok' : 'error', pasoFallido: d.paso_fallido,
                          porcentaje: ok ? 100 : a.porcentaje, mensaje: r.message }));
      } else {
        setAvance(a => ({ ...a, fase: 'fin', estado: 'error', mensaje: r.message }));
        setMsg(r.message);
      }
    } catch (e) {
      setAvance(a => (a ? { ...a, fase: 'fin', estado: 'error', mensaje: 'No se completó el proceso.' } : a));
      setMsg(/network/i.test(e.message || '')
        ? 'El archivo cambió o se cerró después de seleccionarlo. Vuelva a elegirlo y reintente (no lo tenga abierto en Excel).'
        : (e.message || 'Error inesperado.'));
    } finally {
      enCurso.current = false;
      setProceso(null);
    }
  }

  function aplicar() {
    const r = resultado.resumen;
    if (!window.confirm(`Se actualizará el ${t.valor} de ${num(r.items)} ítem(s) en ${num(r.nts)} NT de la vigencia ${anio} `
      + `(${t.nombre}, tarifas ${anioTarifa}). Los totales de las NT se recalculan; el catálogo y la versión enviada `
      + 'a Concertación no cambian.'
      + '\n\n¿Desea continuar?')) return;
    ejecutar('aplicar');
  }

  async function descargarResultado() {
    try {
      // eslint-disable-next-line no-unused-vars
      const { _mensaje, ...datos } = resultado;
      guardarExcel(await descargarResultadoTarifas(datos), `resultado_${tipo}_${anio}.xlsx`);
    } catch (e) { setMsg('No se pudo descargar el resultado: ' + (e.message || '')); }
  }

  return (
    // Ocupa el alto restante de la tarjeta (card-tabla) con scroll propio
    <div style={{ flex: '1 1 0', minHeight: 0, overflowY: 'auto' }}>
      {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}

      {/* Controles en una fila (se acomodan en varias en pantallas angostas) */}
      <div className="d-flex gap-2 flex-wrap align-items-end">
        <div><label className="form-label-xs">Tipo de tarifa</label>
          <select className="form-select form-select-sm" style={{ width: 170 }} value={tipo} disabled={ocupado}
                  onChange={e => setTipo(e.target.value)}>
            <option value="cups">Tarifas CUPS</option>
            <option value="cums">Tarifas CUMS</option>
          </select></div>
        <div><label className="form-label-xs">Año de la tarifa</label>
          <select className="form-select form-select-sm" style={{ width: 100 }} value={anioTarifa} disabled={ocupado}
                  onChange={e => setAnioTarifa(e.target.value)}
                  title="Año de las tarifas del archivo (referencia: se guarda en la carga; no filtra las NT)">
            {ANIOS_TARIFA.map(a => <option key={a} value={a}>{a}</option>)}
          </select></div>
        <div><label className="form-label-xs">Vigencia NT</label>
          <select className="form-select form-select-sm" style={{ width: 100 }} value={anio} disabled={ocupado}
                  onChange={e => setAnio(e.target.value)} title="Vigencia de la nota técnica (año del código NT): filtra las NT">
            {ANIOS_NT.map(a => <option key={a} value={a}>{a}</option>)}
          </select></div>
        <button className="btn btn-sm btn-outline-secondary" onClick={plantilla} disabled={ocupado}>
          <i className="fas fa-file-excel me-1"></i>Descargar plantilla</button>
        <div><label className="form-label-xs">Archivo Excel (.xlsx)</label>
          <input type="file" accept=".xlsx" className="form-control form-control-sm" style={{ width: 280 }}
                 disabled={ocupado} onChange={e => setFile(e.target.files[0] || null)} /></div>
        <button className="btn btn-sm btn-primary" onClick={() => ejecutar('validar')} disabled={ocupado || !file}>
          {proceso === 'validar' ? <span className="spinner-border spinner-border-sm me-1"></span> : <i className="fas fa-list-check me-1"></i>}
          {proceso === 'validar' ? 'Validando…' : 'Validar'}</button>
        <button className="btn btn-sm btn-success" onClick={aplicar} disabled={!puedeAplicar}
                title={puedeAplicar ? 'Aplicar los valores validados' : 'Primero valide el archivo sin errores'}>
          {proceso === 'aplicar' ? <span className="spinner-border spinner-border-sm me-1"></span> : <i className="fas fa-check me-1"></i>}
          {proceso === 'aplicar' ? 'Aplicando…' : 'Aplicar'}</button>
      </div>

      <div className="mt-2 small text-muted">
        <i className="fas fa-circle-info me-1"></i>
        Use <strong>Descargar plantilla</strong> (<code>{t.archivo}</code>, hoja <strong>{t.hoja}</strong>) y diligénciela
        sin cambiar los encabezados. Cada fila asigna el {t.valor} de un <strong>{t.codigo}</strong> a las NT del
        prestador de la <strong>vigencia NT</strong> elegida que están en <strong>En proyección</strong>,{' '}
        <strong>Devuelta</strong> o <strong>Concertación</strong>. El cruce es solo por <code>codigo_habilitacion</code>{' '}
        y <code>{t.col}</code>; departamento, municipio, NIT y prestador son referencia (si no coinciden con el
        prestador registrado, se advierte). Si el prestador tiene varias NT en la vigencia (régimen o modalidad), se
        actualizan todas. El <strong>año de la tarifa</strong> queda registrado en la carga, pero no filtra las NT.{' '}
        {tipo === 'cups' ? 'La tarifa CUPS es un valor entero en pesos.' : 'El costo CUMS admite hasta 4 decimales.'}{' '}
        <strong>Validar</strong> no guarda nada; <strong>Aplicar</strong> actualiza las NT y sus totales (no cambia el
        catálogo ni la versión enviada a Concertación). Las NT se generan sin tarifas (valor unitario $0) y ningún
        recálculo reemplaza los valores asignados aquí.
      </div>

      {avance && <BarraAvanceCarga avance={avance} marcas={proceso === 'aplicar' || resultado?.modo === 'aplicar' ? MARCAS_APLICAR : MARCAS_VALIDAR}
                                   etiqueta="Avance de la actualización de tarifas" />}

      {resultado && <ResumenTarifas key={resultado.modo} r={resultado} t={t} onDescargar={descargarResultado} />}
    </div>
  );
}

// Columnas de cada pestaña del resumen: [clave, título, alineación, formato]
const colsNT = [
  ['codigo_nt', 'Código NT'], ['prestador', 'Prestador'], ['estado_etiqueta', 'Estado'], ['regimen', 'Régimen'],
  ['modalidad_pago', 'Modalidad'], ['items_cambian', 'Ítems que cambian', 'end', num],
  ['total_actual', 'Total actual', 'end', cop], ['total_nuevo', 'Total nuevo', 'end', cop],
  ['diferencia', 'Diferencia', 'end', difCop],
];
const colsItems = (t) => [
  ['codigo_nt', 'Código NT'], ['codigo', t.codigo], ['descripcion', 'Descripción'],
  ['detalle', t.codigo === 'CUPS' ? 'Patología · estadio' : 'Concentración'],
  ['valor_anterior', 'Valor anterior', 'end', cop], ['valor_nuevo', 'Valor nuevo', 'end', cop], ['fila', 'Fila', 'end'],
];
const colsSinNT = (t) => [['fila', 'Fila', 'end'], ['codigo_habilitacion', 'Cód. habilitación'], ['prestador', 'Prestador'],
  ['codigo', t.codigo], ['tarifa', 'Tarifa', 'end', cop], ['motivo', 'Motivo']];
const colsSinCodigo = (t) => [['fila', 'Fila', 'end'], ['codigo_habilitacion', 'Cód. habilitación'], ['prestador', 'Prestador'],
  ['codigo', t.codigo], ['tarifa', 'Tarifa', 'end', cop], ['nts', 'NT del prestador']];
const colsBloqueadas = [['codigo_nt', 'Código NT'], ['prestador', 'Prestador'], ['estado_etiqueta', 'Estado'],
  ['regimen', 'Régimen'], ['modalidad_pago', 'Modalidad']];
const colsAnotacion = [['fila', 'Fila', 'end'], ['columna', 'Columna'], ['valor', 'Valor'], ['motivo', 'Motivo']];

/** Resumen de la validación o de la aplicación: estado de los pasos, totales y pestañas con el detalle. */
function ResumenTarifas({ r, t, onDescargar }) {
  const s = r.resumen || {};
  const secciones = [
    { id: 'nts', titulo: 'NT', icono: 'fa-file-medical', filas: r.nts, cols: colsNT, cuenta: s.nts },
    { id: 'items', titulo: 'Detalle por ítem', icono: 'fa-list', filas: r.items, cols: colsItems(t) },
    { id: 'sin_nt', titulo: 'Filas sin NT', icono: 'fa-circle-question', filas: r.sin_nt, cols: colsSinNT(t), alerta: true },
    { id: 'sin_codigo', titulo: `${t.codigo} no está en la NT`, icono: 'fa-magnifying-glass', filas: r.sin_codigo, cols: colsSinCodigo(t), alerta: true },
    { id: 'bloq', titulo: 'NT no actualizadas (estado)', icono: 'fa-lock', filas: r.nts_bloqueadas, cols: colsBloqueadas, alerta: true },
    { id: 'err', titulo: 'Errores', icono: 'fa-circle-xmark', filas: r.errores, cols: colsAnotacion, error: true },
    { id: 'adv', titulo: 'Advertencias', icono: 'fa-triangle-exclamation', filas: r.advertencias, cols: colsAnotacion, alerta: true },
  ].filter(x => x.filas?.length);
  const [pest, setPest] = useState(secciones[0]?.id);
  const actual = secciones.find(x => x.id === pest) || secciones[0];
  const exito = r.validado && (r.modo === 'validar' ? s.items > 0 : r.aplicado);
  const clase = !r.validado ? 'danger' : exito ? 'success' : 'warning';

  return (
    <div className="mt-3">
      <div className={`alert alert-${clase} py-2 d-flex align-items-center flex-wrap gap-2 mb-2`} style={{ fontSize: '.82rem' }}>
        <i className={`fas ${clase === 'success' ? 'fa-circle-check' : clase === 'danger' ? 'fa-circle-xmark' : 'fa-circle-info'}`}></i>
        <span>{r._mensaje}</span>
        <button className="btn btn-sm btn-outline-secondary ms-auto" onClick={onDescargar}>
          <i className="fas fa-file-excel me-1"></i>Descargar resultado (Excel)</button>
      </div>

      {/* Estado de cada paso (como el modal de la Carga de Bases) */}
      <div className="d-flex gap-2 flex-wrap mb-2">
        {(r.pasos || []).map(p => {
          const e = ESTADO_PASO[p.estado] || ESTADO_PASO.no_ejecutado;
          return (
            <span key={p.paso} className={`badge ${e.badge}`} style={{ fontSize: '.75rem' }}>
              <i className={`fas ${e.icono} me-1`}></i>Paso {p.paso} · {p.nombre}: {e.texto}
              {p.errores ? ` (${num(p.errores)})` : ''}
            </span>);
        })}
      </div>

      {r.validado && (
        <div className="d-flex gap-3 flex-wrap small mb-2">
          <span>Filas del archivo: <strong>{num(s.filas)}</strong></span>
          <span>NT que cambian: <strong>{num(s.nts)}</strong></span>
          <span>Ítems que cambian: <strong>{num(s.items)}</strong></span>
          <span className="text-muted">Ya tenían ese valor: {num(s.sin_cambio)}</span>
          {s.sin_nt > 0 && <span className="text-warning-emphasis">Filas sin NT: {num(s.sin_nt)}</span>}
          {s.sin_codigo > 0 && <span className="text-warning-emphasis">{t.codigo} fuera de las NT: {num(s.sin_codigo)}</span>}
          {s.nts_bloqueadas > 0 && <span className="text-warning-emphasis">NT no actualizadas por su estado: {num(s.nts_bloqueadas)}</span>}
        </div>)}

      {secciones.length > 0 && (<>
        <ul className="nav nav-tabs mb-2">
          {secciones.map(x => (
            <li className="nav-item" key={x.id}>
              <button className={`nav-link py-1${actual?.id === x.id ? ' active' : ''}${x.error ? ' text-danger' : ''}`}
                      style={{ fontSize: '.8rem' }} onClick={() => setPest(x.id)}>
                <i className={`fas ${x.icono} me-1`}></i>{x.titulo}{' '}
                <span className={`badge ${x.error ? 'bg-danger' : x.alerta ? 'bg-warning text-dark' : 'bg-secondary'}`}>
                  {num(x.filas.length)}</span>
              </button>
            </li>))}
        </ul>
        {actual && <TablaResumen filas={actual.filas} cols={actual.cols} />}
      </>)}
    </div>
  );
}

/** Tabla de una sección del resumen (dibuja hasta MAX_FILAS_TABLA filas; el Excel trae todas). */
function TablaResumen({ filas, cols }) {
  return (
    <>
      <div className="tbl-scroll" style={{ maxHeight: 360 }}>
        <table className="table table-hover s-tbl" style={{ minWidth: 900 }}>
          <thead><tr>{cols.map(([k, titulo, al]) => <th key={k} className={al ? `text-${al}` : ''}>{titulo}</th>)}</tr></thead>
          <tbody>
            {filas.slice(0, MAX_FILAS_TABLA).map((f, i) => (
              <tr key={i}>
                {cols.map(([k, , al, fmt]) => (
                  <td key={k} className={`${al ? `text-${al} tabular` : ''}${k === 'descripcion' || k === 'motivo' ? ' celda-multilinea' : ''}`}>
                    {fmt ? fmt(f[k]) : (f[k] ?? '—')}
                  </td>))}
              </tr>))}
          </tbody>
        </table>
      </div>
      <AvisoRecorte total={filas.length} boton="Descargar resultado (Excel)" />
    </>
  );
}
