import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useParams, useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { detalleNota, previewNota, generarNota, actualizarNota, enviarConcertacion, guardarAjustesConcertacion,
         getConteos, descargarPoblacionExcel } from '../../api/notas';
import TablaPrestadores from '../../components/notas/TablaPrestadores';
import TablaServiciosNT, { ordenarEstadios } from '../../components/notas/TablaServiciosNT';
import TablaMedicamentosNT from '../../components/notas/TablaMedicamentosNT';
import TablaPoblacionNT from '../../components/notas/TablaPoblacionNT';
import Regimen from '../../components/Regimen';
import { EDITABLE_EN, etiquetaEstado } from '../../utils/cicloNT';
import TotalFilas from '../../components/TotalFilas';
// Campo de solo lectura (etiqueta + valor como texto) para los datos que no se editan
import CampoLectura from '../../components/CampoLectura';
// Cálculo ÚNICO de servicios (fórmulas de la plantilla NT_RCV)
import { calcularServicio } from '../../utils/calculoServicio';
import { OPCIONES_REGIMEN, regimenSelect } from '../../utils/regimen';

/* ════════════════════════════════════════════════════════════════════
   Nueva Nota Técnica RCV
     Servicio:     fórmulas de la plantilla NT_RCV con la función ÚNICA calcularServicio
                   (utils/calculoServicio.js): Frec. anual = P / ciclo · Frec. mensual = Frec. anual / P ·
                   Cum.An. = Pob × Frec. anual · Cum.Me. = Pob × Frec. mensual ·
                   Costo total (mensual) = Tarifa × Cum.Me. × Servicios habilitados ·
                   valor en la NT = Costo total × P
     Medicamento:  tot = pob × frec_mensual × periodo ; costo = tot × costo_unitario
     Total NT = Σ valores de servicios en el período + Σ costos medicamentos
   ════════════════════════════════════════════════════════════════════ */

const cop = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
const num = (n) => Number(n || 0).toLocaleString('es-CO');
// Fecha AAAA-MM-DD (vigencia del contrato); vacío si no tiene
const fechaCorta = (s) => (s ? String(s).slice(0, 10) : '');
// Etiquetas de estado y etapas: ciclo de vida compartido (utils/cicloNT)

// Grupos de curso de vida (clave BD → etiqueta)
const GRUPOS = [
  ['0-5', 'Primera infancia (0–5)'], ['6-11', 'Infancia (6–11)'],
  ['12-17', 'Adolescencia (12–17)'], ['18-26', 'Juventud (18–26)'],
  ['27-59', 'Adultez (27–59)'], ['60+', 'Vejez (60+)'],
];
// Columnas de estadios ERC
const EST_COLS = [['i', 'Est. I'], ['ii', 'Est. II'], ['3a', 'III-A'], ['3b', 'III-B'],
  ['iv', 'Est. IV'], ['v', 'Est. V'], ['se', 'Sin Est.']];
const PATS = [['dm', 'DM', '#2980b9'], ['hta', 'HTA', '#c0392b'], ['mixtos', 'MIXTOS', '#8e44ad']];

export default function FormNota() {
  const { id } = useParams();
  const navigate = useNavigate();
  const esEdicion = !!id;
  // ?ver=1 → abrir la NT en modo SOLO LECTURA (botón "Ver NT contratada")
  const [sp] = useSearchParams();
  const soloLectura = sp.get('ver') === '1';
  // ?origen=concertacion → vista de Contrataciones (botón "Revisar" del módulo Concertación).
  // No afecta la vista del rol de Proyección.
  const enConcertacion = esEdicion && sp.get('origen') === 'concertacion';
  const rutaVolver = enConcertacion ? '/concertacion' : '/notas';
  // NT recién guardada desde «Nueva Nota Técnica RCV» (se llega con state.desde = 'nueva')
  const location = useLocation();
  const vieneDeNueva = esEdicion && location.state?.desde === 'nueva';

  // ── Estado general ──
  const [nt, setNt] = useState(null);                 // detalle en edición
  const [filtros, setFiltros] = useState(null);       // prestador seleccionado (creación)
  const [periodo, setPeriodo] = useState(12);
  const guardando = useRef(false);   // candado de «Guardar Nota Técnica» (evita doble envío)
  // Contrataciones: meses con los que se hizo el último "Calcular" (escala los totales)
  const [mesesCalc, setMesesCalc] = useState(12);
  const [modalidad, setModalidad] = useState('Cápita');   // Cápita | PGP
  const [fase, setFase] = useState('Tratamiento');
  const [msg, setMsg] = useState('');
  const [proc, setProc] = useState(false);
  const [tab, setTab] = useState('svc');

  // ── Datos calculados (preview) ──
  const [prestador, setPrestador] = useState({ razon_social: '', nit: '', codigo_habilitacion: '', departamento: '', municipio: '' });
  // Régimen de la NT (select S / C): filtra la población, igual que la modalidad de pago
  const [regimen, setRegimen] = useState('Subsidiado');
  const [pob, setPob] = useState(null);               // totales/geo/tipo/sexo/curso_vida/estadios
  const [svcRows, setSvcRows] = useState([]);          // servicios editables
  const [medRows, setMedRows] = useState([]);          // medicamentos editables
  const [pobSus, setPobSus] = useState([]);
  const [pobObj, setPobObj] = useState([]);
  const [generado, setGenerado] = useState(false);

  // Conteos globales de población para las metric-cards (modo creación)
  const [conteosPob, setConteosPob] = useState(null);
  const [descargando, setDescargando] = useState(false);   // Excel de población

  // Resumen de costos EN VIVO en edición (lo actualizan las tablas de ítems)
  const [resumenEd, setResumenEd] = useState(null);
  const onResumenEd = useCallback((r) => r && setResumenEd(r), []);
  // Valor de los servicios en el período, calculado por la tabla con la función única
  // (en Concertación, para el período que se está simulando con «Calcular»)
  const [svcPeriodoEd, setSvcPeriodoEd] = useState(null);
  const onTotalPeriodoEd = useCallback((t) => setSvcPeriodoEd(t), []);
  // Conteos de población en vivo (de la pestaña Susceptible) para el Resumen NT
  const onConteosSus = useCallback((c) => {
    if (!c) return;
    setPob(prev => prev ? {
      ...prev,
      totales: { ...prev.totales, total: c.total, susceptible: c.susceptible, objeto: c.objeto },
      sexo: { femenino: c.femenino, masculino: c.masculino },
    } : prev);
  }, []);

  // Filtros de la tabla de servicios
  const [fSvc, setFSvc] = useState({ pat: '', est: '', cups: '', gpc: '', q: '' });   // + filtros CUPS y Frec.GPC
  const [fMed, setFMed] = useState('');

  // ───────────────────── Carga en modo edición ─────────────────────
  useEffect(() => {
    if (!esEdicion) return;
    detalleNota(id).then(r => {
      if (r.success && r.data) {
        const d = r.data; const db = d.datos_basicos || {};
        setNt(d);
        setPeriodo(db.periodo_meses || 12);
        setMesesCalc(db.periodo_meses || 12);
        setFase(db.fase_atencion || 'Tratamiento');   // fase guardada (si la hay)
        // Normaliza la modalidad guardada ('CÁPITA'/'CAPITA'/'PGP') a las opciones del selector
        setModalidad(/pgp/i.test(db.modalidad_pago || '') ? 'PGP' : 'Cápita');
        setRegimen(regimenSelect(db.regimen));   // 'SUBSIDIADO' guardado → opción «S»
        setPrestador({
          razon_social: d.razon_social || '', nit: d.nit || '',
          codigo_habilitacion: d.codigo_habilitacion || '',
          departamento: d.pss_departamento || '', municipio: d.pss_municipio || '',
        });
        // Reconstruir agregados desde las tablas hijas guardadas
        setPob(construirPobDesdeDetalle(d));
        // Resumen de costos inicial desde los valores guardados de la NT
        setResumenEd({
          valor_total_servicios: Number(d.valor_total_servicios || 0),
          valor_total_medicamentos: Number(d.valor_total_medicamentos || 0),
          valor_total: Number(d.valor_total_servicios || 0) + Number(d.valor_total_medicamentos || 0),
        });
        setGenerado(true);
      }
    });
  }, [id, esEdicion]);

  // Conteos globales de población (total / asignada / pendiente) del resumen de «Seleccione el
  // prestador» (solo en creación). Se vuelven a pedir después de guardar una NT.
  const refrescarConteos = useCallback(
    () => getConteos({}).then(r => r.success && setConteosPob(r.data)).catch(() => {}), []);
  useEffect(() => {
    if (esEdicion) return;
    refrescarConteos();
    // También al volver a la pestaña/ventana: otros usuarios pueden haber guardado NT (que asignan
    // población) mientras la pantalla estaba abierta; así el resumen no queda con cifras viejas.
    const alVolver = () => { if (document.visibilityState === 'visible') refrescarConteos(); };
    window.addEventListener('focus', alVolver);
    document.addEventListener('visibilitychange', alVolver);
    return () => { window.removeEventListener('focus', alVolver); document.removeEventListener('visibilitychange', alVolver); };
  }, [esEdicion, refrescarConteos]);

  // Descarga del Excel de población (susceptible + objeto) de la NT en edición
  async function onDescargarExcel() {
    setDescargando(true);
    try {
      const resp = await descargarPoblacionExcel(id);
      const url = window.URL.createObjectURL(new Blob([resp.data]));
      const a = document.createElement('a');
      // Nombre que envía el backend = código de la NT, ej. "NT-RCV-20260001.xlsx";
      // si no llega, el mismo formato.
      const cd = resp.headers?.['content-disposition'] || '';
      const delServidor = cd.match(/filename="?([^";]+)"?/)?.[1];
      a.href = url;
      a.download = delServidor || `${nt?.codigo_nt || `NT-${id}`}.xlsx`;
      document.body.appendChild(a); a.click(); a.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      // Con responseType 'blob' el error del backend ({success, message…}) llega como Blob:
      // se lee su JSON para mostrar el motivo real (p. ej. «plantilla no disponible»)
      let m = e.response?.data?.message;
      if (!m && e.response?.data instanceof Blob) {
        try { m = JSON.parse(await e.response.data.text()).message; } catch { /* respuesta sin JSON */ }
      }
      setMsg(m || e.message);
    }
    finally { setDescargando(false); }
  }

  // ─── Crear NT desde la tabla de prestadores (nuevo flujo) ───
  // Toma depto/municipio/prestador directamente de la fila seleccionada. Si en la tabla se filtró
  // por «Modalidad Pago», la NT arranca con esa modalidad (se puede cambiar antes de generar).
  function onCrearNT(p, modalidadFiltro) {
    if (modalidadFiltro) setModalidad(modalidadFiltro);
    setFiltros({ cod: p.codigo_habilitacion, depto: p.departamento || '', mun: p.municipio || '' });
    setPrestador({
      razon_social: p.razon_social || '', nit: p.nit || '',
      codigo_habilitacion: p.codigo_habilitacion || '',
      departamento: p.departamento || '', municipio: p.municipio || '',
    });
    setGenerado(false);
    setPob(null); setSvcRows([]); setMedRows([]); setMsg('');
  }
  // Volver a la tabla de prestadores (descartar selección)
  function volverATabla() {
    setFiltros(null); setGenerado(false); setPob(null);
    setSvcRows([]); setMedRows([]); setMsg('');
  }

  // Botón «Volver» del encabezado:
  //  · Nueva NT con un prestador elegido → «Seleccione el prestador para crear la NT» (misma pantalla)
  //  · NT recién guardada desde Nueva NT → vuelve a «Seleccione el prestador» (/notas/nueva)
  //  · NT abierta desde el listado o desde Concertación → vuelve a ese módulo (sin cambios)
  function volver() {
    if (!esEdicion && filtros) { volverATabla(); refrescarConteos(); return; }
    navigate(vieneDeNueva ? '/notas/nueva' : rutaVolver);
  }

  // ───────────────────── Generar NT (preview, sin persistir) ─────────────────────
  async function onGenerar() {
    if (!filtros || !filtros.cod) {
      setMsg('Seleccione un prestador en la tabla para crear la NT.');
      return;
    }
    if (!window.confirm(
      'Se calcularán los datos de población para la nueva Nota Técnica del prestador '
      + `${prestador.razon_social || filtros.cod}.\n\n¿Desea continuar con la generación?`)) return;

    setProc(true); setMsg('');
    try {
      // La población se filtra además por el régimen y la modalidad de pago seleccionados
      const r = await previewNota({ filtros: { ...filtros, regimen, modalidad_pago: modalidad }, periodo_meses: Number(periodo) });
      if (!r.success) { setMsg(r.message); return; }
      const d = r.data;
      // Si no hay población pendiente, avisar y no continuar
      if (d.sin_datos || (d.totales?.susceptible || 0) === 0) {
        setMsg(`No hay población pendiente por asignar para generar la NT (prestador con régimen `
          + `${regimen === 'Contributivo' ? 'C' : 'S'} y modalidad ${modalidad}): ya tiene Código NT o no está cargada.`);
        return;
      }
      setPrestador({
        razon_social: d.prestador?.razon_social || '', nit: d.prestador?.nit || '',
        codigo_habilitacion: d.cod_habilitacion || '',
        departamento: d.prestador?.departamento || '', municipio: d.prestador?.municipio || '',
      });
      // (el régimen ya no se toma de la población: lo define el select y la población viene filtrada)
      setPob({ totales: d.totales, geo: d.geo, tipo: d.tipo, sexo: d.sexo,
        curso_vida: d.curso_vida, estadios: d.estadios });
      // Servicios: población esperada del cálculo COUNTIFS; tarifa de referencia
      setSvcRows((d.servicios || []).map(s => ({
        id: s.id, patologia: s.patologia, estadio: s.estadio, codigo_cups: s.codigo_cups,
        descripcion: s.descripcion, desc_agrupador: s.desc_agrupador, frec_gpc: s.frec_gpc,
        servicios_habilitados: Number(s.servicios_habilitados ?? 1),
        pob: Number(d.pob_por_servicio?.[s.id] ?? d.totales?.objeto ?? 0),
        tarifa: Number(s.tarifa_referencia) || 0,
      })));
      // Medicamentos: población total por defecto; costo unitario de referencia
      setMedRows((d.medicamentos || []).map(m => ({
        id: m.id, codigo_cum: m.codigo_cum, nombre: m.nombre, principio_activo: m.principio_activo,
        concentracion: m.concentracion, via_administracion: m.via_administracion,
        frec_diaria: m.frec_diaria, frec_mensual: Number(m.frec_mensual) || 0,
        pob: Number(d.totales?.objeto || 0), costo_unitario: Number(m.costo_unitario_referencia) || 0,
      })));
      setPobSus(d.pob_susceptible || []);
      setPobObj(d.pob_objeto || []);
      setGenerado(true);
      window.alert(
        `✅ Datos calculados correctamente.\n\n` +
        `• Población total:        ${num(d.totales?.total)}\n` +
        `• Población susceptible:  ${num(d.totales?.susceptible)}\n` +
        `• Población objeto:       ${num(d.totales?.objeto)}\n\n` +
        `Revise los datos y haga clic en "Guardar Nota Técnica" para crearla.`);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }

  // ───────────────────── Guardar / Enviar NT (persistir) ─────────────────────
  async function onGuardar(enviar) {
    // Candado contra el doble envío: además de deshabilitar el botón (proc), un segundo clic que
    // llegue antes de que React vuelva a pintar no hace nada. El backend también lo impide.
    if (guardando.current) return;
    if (!generado || !filtros) { setMsg('Primero genere los datos de población.'); return; }
    if (!window.confirm(enviar
      ? '¿Enviar la Nota Técnica? Quedará disponible para concertación.'
      : '¿Guardar la Nota Técnica con los valores actuales?')) return;
    guardando.current = true;
    setProc(true); setMsg('');
    try {
      const payload = {
        filtros: { ...filtros, regimen, modalidad_pago: modalidad },
        periodo_meses: Number(periodo), modalidad_pago: modalidad,
        servicios: svcRows.map(s => ({ id_catalogo: s.id, poblacion: Math.round(s.pob), tarifa: Math.round(s.tarifa) })),
        medicamentos: medRows.map(m => ({ id_catalogo: m.id, poblacion: Math.round(m.pob), costo_unitario: Math.round(m.costo_unitario) })),
      };
      const r = await generarNota(payload);
      if (!r.success) { setMsg(r.message); return; }
      if (enviar) {
        try { await enviarConcertacion(r.data.id); } catch { /* queda en creación si falla */ }
      }
      // Al guardar, la población usada queda asignada a la NT (userAsignado = Código NT):
      // se refrescan los conteos para que «pendiente» baje y «asignada» suba
      await refrescarConteos();
      const asignados = r.data.poblacion_asignada;
      window.alert(`✅ ${r.message}` + (asignados != null
        ? `\n\n${Number(asignados).toLocaleString('es-CO')} registro(s) de población quedaron asignados a ${r.data.codigo_nt}.`
        : ''));
      // state.desde: el «Volver» de la NT guardada regresa a «Seleccione el prestador»
      navigate(`/notas/${r.data.id}`, { state: { desde: 'nueva' } });
    } catch (e) {
      setMsg(e.response?.data?.message || e.message);
      // 409 / 422: la población ya no está pendiente (otra NT la tomó). Los datos calculados quedan
      // viejos: se exige volver a «Generar NT» y se refrescan los conteos.
      if ([409, 422].includes(e.response?.status)) { setGenerado(false); refrescarConteos(); }
    }
    finally { setProc(false); guardando.current = false; }
  }

  // ───────────────────── Actualizar (edición, acumulativo) ─────────────────────
  async function onActualizar() {
    setProc(true); setMsg('');
    try {
      const chk = await actualizarNota(id, false);
      if (!chk.success) { setMsg(chk.message); return; }
      if ((chk.data.nuevos || 0) === 0) { window.alert(`ℹ️ ${chk.data.mensaje}`); return; }
      if (!window.confirm(`Se encontraron ${chk.data.nuevos} registros nuevos (actuales: ${chk.data.total_anterior}).\n¿Agregarlos a la NT?`)) return;
      const ap = await actualizarNota(id, true);
      if (ap.success) { window.alert(`✅ ${ap.data.resumen}`); detalleNota(id).then(r => r.success && setNt(r.data)); }
      else setMsg(ap.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }

  // ───────────────────── Calcular (vista de Contrataciones) ─────────────────────
  // Simula el valor para otro período sin guardar: la tabla de servicios recalcula sus filas con
  // la función única para esos meses (las actividades ANUALES no se prorratean).
  function onCalcular() {
    setMesesCalc(Number(periodo) || 12);
  }

  // ───────────────────── Guardar ajustes (vista de Contrataciones) ─────────────────────
  // Persiste período (meses a contratar) y fase de la NT actual; el backend recalcula
  // el valor de la NT para ese período. Los servicios/medicamentos se guardan por fila.
  async function onGuardarAjustes() {
    setProc(true); setMsg('');
    try {
      const r = await guardarAjustesConcertacion(id, { periodo_meses: Number(periodo), fase_atencion: fase });
      if (r.success) {
        setMesesCalc(Number(periodo));        // los totales quedan calculados con lo guardado
        window.alert(`✅ ${r.message}\nPeríodo: ${r.data.periodo_meses} mes(es) · Valor NT: ${cop(r.data.valor_nota_tecnica)}`);
        // Recarga la NT y su resumen guardado (el backend recalculó los valores del nuevo período)
        detalleNota(id).then(x => {
          if (!x.success) return;
          setNt(x.data);
          const sv = Number(x.data.valor_total_servicios || 0), md = Number(x.data.valor_total_medicamentos || 0);
          setResumenEd({ valor_total_servicios: sv, valor_total_medicamentos: md, valor_total: sv + md });
        });
      } else setMsg(r.message || 'No se pudieron guardar los ajustes.');
    } catch (e) {
      setMsg('No se pudieron guardar los ajustes: ' + (e.response?.data?.message || e.message));
    } finally { setProc(false); }
  }

  async function onEnviarConcertacion() {
    if (!window.confirm('¿Enviar esta NT a concertación? No podrás editar la población luego.')) return;
    setProc(true); setMsg('');
    try {
      const r = await enviarConcertacion(id);
      if (r.success) { window.alert('✅ ' + r.message); detalleNota(id).then(x => x.success && setNt(x.data)); }
      else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }

  // ───────────────────── Cálculos en vivo ─────────────────────
  // Servicios: función ÚNICA (H, I, K, L, N y valor en el período = N × P)
  const svcCalc = useMemo(() => svcRows.map(s => calcularServicio({
    periodo, periodicidad: s.frec_gpc, poblacion: s.pob, tarifa: s.tarifa,
    serviciosHabilitados: s.servicios_habilitados,
  })), [svcRows, periodo]);

  const medCalc = useMemo(() => medRows.map(m => {
    const tot = m.pob * m.frec_mensual * periodo;
    const costo = tot * m.costo_unitario;
    return { tot, costo };
  }), [medRows, periodo]);

  const totSvc = useMemo(() => svcCalc.reduce((a, c) => a + c.valor_periodo, 0), [svcCalc]);
  const totMed = useMemo(() => medCalc.reduce((a, c) => a + c.costo, 0), [medCalc]);
  const totalNT = totSvc + totMed;

  // En edición los valores guardados ya son del PERÍODO de la NT. Servicios: el valor que calcula
  // la tabla con la función única (en Concertación, para los meses simulados); si aún no lo informó,
  // el guardado. Medicamentos: el guardado, escalado a los meses simulados (lineal por mes).
  const periodoGuardado = Number(nt?.datos_basicos?.periodo_meses) || 12;
  const totSvcEd = svcPeriodoEd ?? Number(resumenEd?.valor_total_servicios || 0);
  const totMedEd = Number(resumenEd?.valor_total_medicamentos || 0) * (enConcertacion ? mesesCalc / periodoGuardado : 1);
  const totSvcView = esEdicion ? totSvcEd : totSvc;
  const totMedView = esEdicion ? totMedEd : totMed;
  const totalView = totSvcView + totMedView;

  // Filtros de las tablas
  const svcVis = useMemo(() => svcRows.map((s, i) => ({ ...s, _i: i })).filter(s =>
    (!fSvc.pat || (s.patologia || '').toUpperCase() === fSvc.pat) &&
    (!fSvc.est || (s.estadio || '').toUpperCase() === fSvc.est.toUpperCase()) &&
    // Filtros por CUPS y Frec.GPC
    (!fSvc.cups || (s.codigo_cups || '').toLowerCase().includes(fSvc.cups.trim().toLowerCase())) &&
    (!fSvc.gpc || (s.frec_gpc || '') === fSvc.gpc) &&
    (!fSvc.q || (s.codigo_cups || '').toLowerCase().includes(fSvc.q.toLowerCase()) ||
      (s.descripcion || '').toLowerCase().includes(fSvc.q.toLowerCase()))
  ), [svcRows, fSvc]);
  // Opciones de los filtros de servicios: valores presentes en la NT
  const svcEstadios = useMemo(() => ordenarEstadios(svcRows.map(s => s.estadio)), [svcRows]);
  const svcFrecuencias = useMemo(() => [...new Set(svcRows.map(s => s.frec_gpc).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, 'es')), [svcRows]);

  const medVis = useMemo(() => medRows.map((m, i) => ({ ...m, _i: i })).filter(m =>
    !fMed || (`${m.codigo_cum}${m.nombre}${m.principio_activo}`).toLowerCase().includes(fMed.toLowerCase())
  ), [medRows, fMed]);

  // Helpers de edición de filas
  const setSvc = useCallback((i, campo, val) => setSvcRows(rs => {
    const c = [...rs]; c[i] = { ...c[i], [campo]: Math.max(0, Number(val) || 0) }; return c;
  }), []);
  const setMed = useCallback((i, campo, val) => setMedRows(rs => {
    const c = [...rs]; c[i] = { ...c[i], [campo]: Math.max(0, Number(val) || 0) }; return c;
  }), []);

  // Bloqueo por ETAPA del ciclo de vida (el backend aplica la misma regla):
  //   · desde Notas Técnicas RCV → editable solo en ① Proyección (En proyección / Devuelta)
  //   · desde Concertación       → editable solo en ② «Concertación» (una NT «Concertada» ya tiene contrato)
  // Al avanzar de etapa, la anterior queda en solo lectura.
  const etapaPantalla = enConcertacion ? 'CONCERTACION' : 'PROYECCION';
  const ntEditable = !soloLectura && (!esEdicion || EDITABLE_EN[etapaPantalla].includes(nt?.estado));
  // Con contrato asignado (número registrado o estado de aprobación/posterior)
  // la NT ya no se modifica: el botón "Actualizar datos" no se renderiza.
  const tieneContrato = !!String(nt?.datos_basicos?.numero_contrato ?? '').trim() ||
    ['CONCERTADA', 'EN_EVALUACION', 'EVALUADA', 'ENVIADO_IPS', 'LIQUIDADA'].includes(nt?.estado);

  const cv = pob?.curso_vida || {};
  const est = pob?.estadios || {};
  const geo = pob?.geo || {}; const tipo = pob?.tipo || {}; const tot = pob?.totales || {}; const sexo = pob?.sexo || {};
  const tcv = GRUPOS.reduce((a, [g]) => {
    const r = cv[g] || {}; a.d += r.dm || 0; a.h += r.hta || 0; a.m += r.mixtos || 0; return a;
  }, { d: 0, h: 0, m: 0 });

  return (
    <div>
      {/* Encabezado de la NT (edición, o creación con prestador elegido). En el paso 1 de
          "Nueva NT" el título y "Volver" van dentro de la tarjeta de prestadores. */}
      {(esEdicion || filtros) && (
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0">
          <i className="fas fa-heart-pulse me-2 text-danger"></i>
          {esEdicion ? `Editar NT · ${nt?.codigo_nt || ''}` : 'Nueva Nota Técnica RCV'}
          {esEdicion && nt?.estado ? ` · ${etiquetaEstado(nt.estado)}` : ''}
        </h5>
        {/* (El número de contrato ahora se muestra en el campo "N.º Contrato" del formulario) */}
        <div className="ms-auto d-flex align-items-center gap-2">
          {/* Acción de cálculo de la NT (antes al final de la fila de condiciones):
              Contrataciones → Calcular · Proyección → Actualizar datos · Nueva NT → Generar NT */}
          {enConcertacion ? (
            <button type="button" className="btn btn-sm btn-warning"
                    onClick={onCalcular} title={`Calcular el valor para ${periodo} mes(es)`}>
              <i className="fas fa-calculator me-1"></i>Calcular
            </button>
          ) : esEdicion ? (!tieneContrato && (
            <button type="button" className="btn btn-sm btn-warning"
                    onClick={onActualizar} disabled={proc || !ntEditable}
                    title={ntEditable ? 'Actualizar datos' : 'NT en concertación: edición bloqueada'}>
              <i className="fas fa-rotate me-1"></i>{proc ? '…' : 'Actualizar datos'}
            </button>
          )) : filtros && (
            <button type="button" className="btn btn-sm btn-primary" onClick={onGenerar} disabled={proc}>
              <i className="fas fa-bolt me-1"></i>{proc ? 'Calculando…' : 'Generar NT'}
            </button>
          )}
          {/* Descargar Excel de población (susceptible + objeto) — en vista de NT existente */}
          {esEdicion && (
            <button className="btn btn-sm btn-outline-success" onClick={onDescargarExcel} disabled={descargando}>
              {descargando
                ? <><span className="spinner-border spinner-border-sm me-1"></span>Generando…</>
                : <><i className="fas fa-file-excel me-1"></i>Descargar NT-RCV (Excel)</>}
            </button>
          )}
          <button className="btn btn-sm btn-outline-secondary" onClick={volver}
                  title={(!esEdicion && filtros) || vieneDeNueva ? 'Volver a Seleccione el prestador' : undefined}>
            <i className="fas fa-arrow-left me-1"></i>Volver
          </button>
        </div>
      </div>
      )}

      {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}

      {/* ═══ PASO 1 (creación): tarjeta de prestadores con el mismo diseño del listado
              "Notas Técnicas RCV" (título, filtros en una fila, tabla y resumen de población) ═══ */}
      {!esEdicion && !filtros && (
        <TablaPrestadores onCrearNT={onCrearNT} conteos={conteosPob} onVolver={() => navigate('/notas')} />
      )}

      {/* ═══ FORMULARIO DE LA NT (edición, o tras elegir prestador en creación) ═══ */}
      {(esEdicion || filtros) && (
      <>
      {/* ═══ DATOS DEL PRESTADOR / NT ═══ */}
      <div className="nt-section">
        <div className="nt-sb">
          {/* (Se quitó la fila «chip del prestador · Cambiar prestador · N pendientes»: el prestador ya
              se ve en los campos de abajo, «Volver» regresa a «Seleccione el prestador» y la población
              está en el Resumen NT.) */}

          {/* ── Fila 1: datos del PRESTADOR y de la NT (solo consulta → texto, no input).
                 Prestador 1/4 + NIT, Código, Departamento, Municipio, Régimen y Fase 1/8 cada uno
                 (.nt-col-8) = 100 %. La fila 2 usa las mismas medidas para quedar alineada. ── */}
          <div className="row g-2">
            <div className="col-12 col-md-3">
              <CampoLectura etiqueta="Prestador NT" requerido valor={prestador.razon_social}
                            vacio="Se completará al generar…" />
            </div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="NIT Prestador" valor={prestador.nit} /></div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Código Habilitación" valor={prestador.codigo_habilitacion} /></div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Departamento" valor={prestador.departamento} /></div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Municipio" valor={prestador.municipio} /></div>
            {/* Régimen, a la derecha de Municipio: select con S y C (el valor enviado es el nombre
                completo, que es como lo guarda la carga de población). Filtra la población igual que
                Modalidad Pago; si cambia, hay que volver a generar. Bloqueado en una NT ya creada. */}
            <div className="col-6 nt-col-8">
              <label className="form-label" htmlFor="nt-regimen">Régimen</label>
              <select id="nt-regimen" className="form-select form-select-sm" value={regimen} disabled={esEdicion}
                      title={regimen} onChange={e => { setRegimen(e.target.value); setGenerado(false); setPob(null); }}>
                {/* NT antigua con un régimen distinto de S/C: se muestra vacío en lugar de inventar uno */}
                {!regimen && <option value="">—</option>}
                {OPCIONES_REGIMEN.map(o => <option key={o.valor} value={o.valor}>{o.etiqueta}</option>)}
              </select>
            </div>
            {/* Fase de atención, a la derecha de Régimen: solo consulta (texto). Se sigue enviando el
                valor actual al generar / actualizar la NT y en los ajustes de Concertación. */}
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Fase Atención" valor={fase} /></div>
          </div>

          {/* ── Fila 2: contrato, período y modalidad.
                 N.º contrato 1/4 (bajo Prestador) + Fecha inicio, Fecha fin, Período y Modalidad 1/8 cada
                 uno (alineados bajo NIT, Código, Departamento y Municipio). Los bloqueos por etapa no
                 cambian: Período y Modalidad se bloquean en una NT ya creada (salvo Período en Concertación). ── */}
          <div className="row g-2 align-items-end nt-fila-sep">
            {/* Datos del contrato (solo consulta): se registran al asignar el contrato en Concertación */}
            <div className="col-6 col-md-3">
              <CampoLectura etiqueta="N.º Contrato" valor={nt?.datos_basicos?.numero_contrato} vacio="Sin asignar" />
            </div>
            <div className="col-6 nt-col-8">
              <CampoLectura etiqueta="Fecha inicio" valor={fechaCorta(nt?.datos_basicos?.fecha_inicio)} />
            </div>
            <div className="col-6 nt-col-8">
              <CampoLectura etiqueta="Fecha fin" valor={fechaCorta(nt?.datos_basicos?.fecha_fin)} />
            </div>
            {/* Período, a la derecha de Fecha fin: meses de la NT (1 a 12). Editable al crear la NT y
                en Concertación (meses a contratar) */}
            <div className="col-6 nt-col-8">
              <label className="form-label" htmlFor="nt-periodo">Período (m)</label>
              <select id="nt-periodo" className="form-select form-select-sm" value={periodo}
                      title={enConcertacion ? 'Meses a contratar' : 'Meses de la nota técnica'}
                      disabled={!enConcertacion && esEdicion}
                      onChange={e => setPeriodo(Number(e.target.value))}>
                {Array.from({ length: 12 }, (_, i) => i + 1).map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </div>
            {/* Modalidad, a la derecha de Período: solo Cápita y PGP. Además filtra la población por
                ModalidadPago. Bloqueada en una NT ya creada. */}
            <div className="col-6 nt-col-8">
              <label className="form-label" htmlFor="nt-modalidad">Modalidad Pago</label>
              <select id="nt-modalidad" className="form-select form-select-sm" value={modalidad} disabled={esEdicion}
                      onChange={e => { setModalidad(e.target.value); setGenerado(false); setPob(null); }}>
                <option value="Cápita">Cápita</option>
                <option value="PGP">PGP</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      {/* ═══ POBLACIÓN: Curso de Vida + Geografía + Resumen NT ═══ */}
      {pob && (
        <div className="row g-2 mb-2">
          {/* Curso de vida */}
          <div className="col">
            <div className="nt-section h-100">
              <div className="nt-sh"><i className="fas fa-people-group"></i>Población por Curso de Vida
                <span className="ms-auto"><i className="fas fa-lock fa-xs"></i></span></div>
              <div className="nt-sb p-2">
                <table className="table table-bordered cv-tbl mb-0">
                  <thead><tr><th className="td-g">Grupo Etáreo</th><th>DM</th><th>HTA</th><th>MIXTOS</th></tr></thead>
                  <tbody>
                    {GRUPOS.map(([g, lbl]) => {
                      const r = cv[g] || {};
                      return (<tr key={g}>
                        <td className="td-g">{lbl}</td>
                        <td>{r.dm || 0}</td><td>{r.hta || 0}</td><td>{r.mixtos || 0}</td>
                      </tr>);
                    })}
                  </tbody>
                  <tfoot><tr className="cv-total-row">
                    <td className="td-g">TOTAL</td><td>{tcv.d}</td><td>{tcv.h}</td><td>{tcv.m}</td>
                  </tr></tfoot>
                </table>
              </div>
            </div>
          </div>

          {/* Distribución geográfica + resumen poblacional */}
          <div className="col">
            <div className="nt-section h-100">
              <div className="nt-sh"><i className="fas fa-map-location-dot"></i>Distribución Geográfica y Tipo Población
                <span className="ms-auto"><i className="fas fa-lock fa-xs"></i></span></div>
              <div className="nt-sb p-0">
                <table className="table table-bordered geo-tbl mb-0">
                  <thead><tr>
                    <th colSpan={2} className="geo-th">Área de Residencia</th>
                    <th colSpan={2} className="geo-th">Tipo de Población</th>
                  </tr></thead>
                  <tbody>
                    {/* Tipo de población: solo Indígena y Otro grupo poblacional (celdas 3-4 vacías) */}
                    <tr><td className="geo-lbl">U1 – Cabecera</td><td className="geo-val">{geo.u1 || 0}</td>
                        <td className="geo-lbl">Indígena</td><td className="geo-val">{tipo.indigena || 0}</td></tr>
                    <tr><td className="geo-lbl">U2 – Centro</td><td className="geo-val">{geo.u2 || 0}</td>
                        <td className="geo-lbl">Otro grupo poblacional</td><td className="geo-val">{tipo.otro_grupo || 0}</td></tr>
                    <tr><td className="geo-lbl">R1 – Resto Rural</td><td className="geo-val">{geo.r1 || 0}</td>
                        <td colSpan={2}></td></tr>
                    <tr><td className="geo-lbl">R2 – Disperso</td><td className="geo-val">{geo.r2 || 0}</td>
                        <td colSpan={2}></td></tr>
                  </tbody>
                </table>
                <table className="table table-bordered geo-tbl mb-0" style={{ borderTop: '2px solid #3d4a5c' }}>
                  <thead><tr><th colSpan={4} style={{ background: '#3d4a5c', color: '#fff', fontSize: '.63rem', textTransform: 'uppercase', padding: '3px 8px' }}>Resumen Poblacional</th></tr></thead>
                  <tbody>
                    <tr><td className="geo-lbl">Total</td><td className="geo-val fw-semibold">{num(tot.total)}</td>
                        <td className="geo-lbl">Susceptible</td><td className="geo-val"><span className="badge bg-info text-dark">{num(tot.susceptible)}</span></td></tr>
                    <tr><td className="geo-lbl">Objeto</td><td className="geo-val"><span className="badge bg-success">{num(tot.objeto)}</span></td>
                        <td className="geo-lbl">Sin Estudio</td><td className="geo-val">{num(tot.sin_estudio)}</td></tr>
                    <tr><td className="geo-lbl">Estudiada</td><td className="geo-val">{num(tot.estudiada)}</td>
                        <td className="geo-lbl" style={{ color: '#d63384', fontWeight: 700 }}>F (Femenino)</td><td className="geo-val"><span className="badge" style={{ background: '#d63384' }}>{num(sexo.femenino)}</span></td></tr>
                    <tr><td className="geo-lbl" style={{ color: '#0d6efd', fontWeight: 700 }}>M (Masculino)</td><td className="geo-val"><span className="badge bg-primary">{num(sexo.masculino)}</span></td>
                        <td colSpan={2}></td></tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Resumen NT (costos) */}
          <div className="col-auto d-flex align-items-stretch">
            <div className="nt-section h-100" style={{ minWidth: 190 }}>
              <div className="nt-sh" style={{ background: '#3d4a5c', color: '#fff' }}><i className="fas fa-calculator me-1"></i>Resumen NT</div>
              <div className="nt-sb d-flex flex-column gap-2" style={{ background: '#f8f9fa' }}>
                <div className="d-flex flex-column">
                  <span style={{ fontSize: '.78rem', color: '#6c757d' }}>Servicios y Tecnologías</span>
                  <span className="fw-semibold" style={{ fontSize: '1.05rem', color: '#0d6efd' }}>{cop(totSvcView)}</span>
                </div>
                <div className="d-flex flex-column">
                  <span style={{ fontSize: '.78rem', color: '#6c757d' }}>Medicamentos</span>
                  <span className="fw-semibold" style={{ fontSize: '1.05rem', color: '#fd7e14' }}>{cop(totMedView)}</span>
                </div>
                <hr className="my-1" />
                <div className="d-flex flex-column">
                  <span style={{ fontSize: '.78rem', color: '#6c757d' }}>TOTAL NT</span>
                  <span className="fw-bold" style={{ fontSize: '1.3rem', color: '#198754' }}>{cop(totalView)}</span>
                </div>
                {enConcertacion && (
                  <span className="text-muted" style={{ fontSize: '.7rem' }}>
                    <i className="fas fa-calendar-days me-1"></i>Calculado para {mesesCalc} {mesesCalc === 1 ? 'mes' : 'meses'}
                  </span>)}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ═══ ESTADIOS ERC ═══ */}
      {pob && (
        <div className="nt-section">
          <div className="nt-sh"><i className="fas fa-chart-gantt"></i>Distribución por Estadios ERC</div>
          <div className="nt-sb" style={{ padding: '6px 8px', overflowX: 'auto' }}>
            <table className="table table-bordered est-tbl mb-0" style={{ width: '100%' }}>
              <thead><tr>
                <th>Pat.</th>{EST_COLS.map(([, l]) => <th key={l}>{l}</th>)}<th>TOTAL</th>
              </tr></thead>
              <tbody>
                {PATS.map(([pp, lbl, col]) => {
                  const e = est[pp] || {};
                  const t = EST_COLS.reduce((a, [k]) => a + (e[k] || 0), 0);
                  return (<tr key={pp}>
                    <td><span className="badge" style={{ background: col, fontSize: '.65rem' }}>{lbl}</span></td>
                    {EST_COLS.map(([k]) => <td key={k}>{e[k] || 0}</td>)}
                    <td className="fw-bold">{t}</td>
                  </tr>);
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ═══ PESTAÑAS EN EDICIÓN (gestión CRUD de ítems de la NT) ═══ */}
      {esEdicion && nt && (
        <div className="nt-section">
          <div className="nt-sh"><i className="fas fa-table-list"></i>Servicios, Tecnologías y Medicamentos</div>
          <ul className="nav nav-tabs nt-tabs px-3 pt-2">
            <li className="nav-item"><button className={`nav-link${tab === 'svc' ? ' active' : ''}`} onClick={() => setTab('svc')}>
              <i className="fas fa-stethoscope me-1"></i>Servicios y Tecnologías</button></li>
            <li className="nav-item"><button className={`nav-link${tab === 'med' ? ' active' : ''}`} onClick={() => setTab('med')}>
              <i className="fas fa-pills me-1"></i>Medicamentos</button></li>
            <li className="nav-item"><button className={`nav-link${tab === 'sus' ? ' active' : ''}`} onClick={() => setTab('sus')}>
              <i className="fas fa-users me-1"></i>Base Pob. Susceptible</button></li>
            <li className="nav-item"><button className={`nav-link${tab === 'obj' ? ' active' : ''}`} onClick={() => setTab('obj')}>
              <i className="fas fa-user-check me-1"></i>Base Pob. Objeto</button></li>
          </ul>
          <div className="px-3 pb-3">
            {/* Se mantienen montadas con display:none para no perder datos al cambiar de pestaña */}
            <div style={{ display: tab === 'svc' ? 'block' : 'none' }}>
              {/* En la vista de Contrataciones la tabla muestra "Asignar tarifa" en lugar de "Agregar tecnología" */}
              <TablaServiciosNT idNt={nt.id} editable={ntEditable} onResumen={onResumenEd} enConcertacion={enConcertacion}
                                periodo={enConcertacion ? mesesCalc : undefined} onTotalPeriodo={onTotalPeriodoEd} />
            </div>
            <div style={{ display: tab === 'med' ? 'block' : 'none' }}>
              {/* Medicamentos: se editan solo en ① Proyección; en Concertación quedan en solo lectura */}
              <TablaMedicamentosNT idNt={nt.id} editable={ntEditable && !enConcertacion} onResumen={onResumenEd} />
            </div>
            <div style={{ display: tab === 'sus' ? 'block' : 'none' }}>
              <TablaPoblacionNT idNt={nt.id} tipo="sus" onConteos={onConteosSus} />
            </div>
            <div style={{ display: tab === 'obj' ? 'block' : 'none' }}>
              <TablaPoblacionNT idNt={nt.id} tipo="obj" />
            </div>
          </div>
        </div>
      )}

      {/* ═══ SERVICIOS + MEDICAMENTOS + PESTAÑAS (solo creación con datos) ═══ */}
      {!esEdicion && generado && (
        <div className="nt-section">
          <div className="nt-sh"><i className="fas fa-table-list"></i>Servicios, Tecnologías y Medicamentos</div>
          <ul className="nav nav-tabs nt-tabs px-3 pt-2">
            <li className="nav-item"><button className={`nav-link${tab === 'svc' ? ' active' : ''}`} onClick={() => setTab('svc')}>
              <i className="fas fa-stethoscope me-1"></i>Servicios y Tecnologías <span className="badge bg-secondary ms-1">{svcRows.length}</span></button></li>
            <li className="nav-item"><button className={`nav-link${tab === 'med' ? ' active' : ''}`} onClick={() => setTab('med')}>
              <i className="fas fa-pills me-1"></i>Medicamentos <span className="badge bg-secondary ms-1">{medRows.length}</span></button></li>
            <li className="nav-item"><button className={`nav-link${tab === 'sus' ? ' active' : ''}`} onClick={() => setTab('sus')}>
              <i className="fas fa-users me-1"></i>Base Pob. Susceptible <span className="badge bg-secondary ms-1">{pobSus.length}</span></button></li>
            <li className="nav-item"><button className={`nav-link${tab === 'obj' ? ' active' : ''}`} onClick={() => setTab('obj')}>
              <i className="fas fa-user-check me-1"></i>Base Pob. Objeto <span className="badge bg-secondary ms-1">{pobObj.length}</span></button></li>
          </ul>

          <div className="px-3 pb-3">
            {/* TAB SERVICIOS */}
            {tab === 'svc' && (<>
              <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
                <select className="form-select form-select-sm w-auto" value={fSvc.pat} onChange={e => setFSvc({ ...fSvc, pat: e.target.value })}>
                  <option value="">Todas las patologías</option><option value="DM">DM</option><option value="HTA">HTA</option><option value="MIXTOS">MIXTOS</option>
                </select>
                {/* Filtros por ESTADIO, CUPS y Frec.GPC (a la derecha de la patología) */}
                <select className="form-select form-select-sm w-auto" value={fSvc.est} onChange={e => setFSvc({ ...fSvc, est: e.target.value })} aria-label="Estadio">
                  <option value="">Estadio: todos</option>
                  {svcEstadios.map(e => <option key={e} value={e}>{e}</option>)}
                </select>
                <input type="text" className="form-control form-control-sm" placeholder="CUPS" style={{ width: 110 }}
                       value={fSvc.cups || ''} onChange={e => setFSvc({ ...fSvc, cups: e.target.value })} aria-label="Código CUPS" />
                <select className="form-select form-select-sm w-auto" value={fSvc.gpc || ''} onChange={e => setFSvc({ ...fSvc, gpc: e.target.value })} aria-label="Frecuencia GPC">
                  <option value="">Frec.GPC: todas</option>
                  {svcFrecuencias.map(g => <option key={g} value={g}>{g}</option>)}
                </select>
                <input type="text" className="form-control form-control-sm" placeholder="🔍 CUPS o descripción…"
                       style={{ maxWidth: 220 }} value={fSvc.q} onChange={e => setFSvc({ ...fSvc, q: e.target.value })} />
                <button className="btn btn-xs btn-outline-secondary" onClick={() => setFSvc({ pat: '', est: '', cups: '', gpc: '', q: '' })}>Limpiar</button>
                {/* Total de filas mostradas (con los filtros de patología y búsqueda aplicados) */}
                <TotalFilas total={svcVis.length} />
              </div>
              {/* Alto FIJO (tabla-scroll, el mismo en todas las tablas): igual con pocas o muchas filas; scroll interno y encabezado fijo */}
              <div className="tbl-scroll tabla-scroll">
                <table className="table table-bordered s-tbl" style={{ minWidth: 1080 }}>
                  <thead><tr>
                    <th>PAT</th><th>ESTADIO</th><th>CUPS</th><th>Servicio / Tecnología</th><th>Agrupador</th>
                    {/* «Costo total» = N de la plantilla (allí rotulada como un segundo «TARIFA») */}
                    <th>Frec.GPC</th><th>F.Anual</th><th>F.Mens.</th><th>Pob.Esp.</th><th>Cum.An.</th><th>Cum.Me.</th><th>Tarifa</th><th>Costo total</th>
                  </tr></thead>
                  <tbody>
                    {svcVis.map(s => {
                      const c = svcCalc[s._i] || {};
                      const bc = s.patologia === 'DM' ? '#2980b9' : s.patologia === 'HTA' ? '#c0392b' : '#8e44ad';
                      return (<tr key={s.id}>
                        <td><span className="badge" style={{ background: bc }}>{s.patologia}</span></td>
                        <td><span className="badge bg-secondary" style={{ fontSize: '.65rem' }}>{s.estadio}</span></td>
                        <td><code style={{ fontSize: '.67rem' }}>{s.codigo_cups}</code></td>
                        <td style={{ fontSize: '.67rem', minWidth: 200 }}>{s.descripcion}</td>
                        <td style={{ fontSize: '.65rem' }}>{s.desc_agrupador || ''}</td>
                        <td><span className="badge bg-light text-dark border" style={{ fontSize: '.64rem' }}>{s.frec_gpc || '—'}</span></td>
                        <td className="text-center">{c.frec_anual % 1 === 0 ? c.frec_anual : (c.frec_anual || 0).toFixed(4)}</td>
                        <td className="text-center">{(c.frec_mensual || 0).toFixed(4)}</td>
                        <td><input type="number" min={0} value={s.pob} onChange={e => setSvc(s._i, 'pob', e.target.value)} /></td>
                        <td className="text-center">{(c.cumplimiento_anual || 0).toFixed(2)}</td>
                        <td className="text-center">{(c.cumplimiento_mensual || 0).toFixed(4)}</td>
                        <td><input type="number" min={0} value={s.tarifa} onChange={e => setSvc(s._i, 'tarifa', e.target.value)} /></td>
                        <td style={{ fontWeight: 600, color: c.costo_total > 0 ? '#155724' : '#6c757d' }}
                            title={`Valor en ${periodo} mes(es): ${cop(c.valor_periodo)}`}>{cop(c.costo_total)}</td>
                      </tr>);
                    })}
                  </tbody>
                </table>
              </div>
            </>)}

            {/* TAB MEDICAMENTOS */}
            {tab === 'med' && (<>
              <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
                <input type="text" className="form-control form-control-sm" placeholder="🔍 CUM, nombre, principio activo…"
                       style={{ maxWidth: 280 }} value={fMed} onChange={e => setFMed(e.target.value)} />
                <button className="btn btn-xs btn-outline-secondary" onClick={() => setFMed('')}>Limpiar</button>
                {/* Total de filas mostradas (con la búsqueda aplicada) */}
                <TotalFilas total={medVis.length} />
              </div>
              {/* Alto FIJO (tabla-scroll, el mismo en todas las tablas): mismo alto que la pestaña de servicios */}
              <div className="tbl-scroll tabla-scroll">
                <table className="table table-bordered s-tbl" style={{ minWidth: 985 }}>
                  <thead><tr>
                    <th>Cód. CUM</th><th>Nombre</th><th>Principio Activo</th><th>Concentración</th><th>Vía</th>
                    <th>F.Día</th><th>F.Mes</th><th>Pob.</th><th>Tot.Año</th><th>Costo U.</th><th>Costo An.</th>
                  </tr></thead>
                  <tbody>
                    {medVis.map(m => {
                      const c = medCalc[m._i] || {};
                      return (<tr key={m.id}>
                        <td><code style={{ fontSize: '.67rem' }}>{m.codigo_cum}</code></td>
                        <td style={{ fontSize: '.67rem' }}>{m.nombre}</td>
                        <td style={{ fontSize: '.67rem' }}>{m.principio_activo || '—'}</td>
                        <td style={{ fontSize: '.67rem' }}>{m.concentracion || '—'}</td>
                        <td style={{ fontSize: '.67rem' }}>{m.via_administracion || '—'}</td>
                        <td className="text-center">{m.frec_diaria}</td>
                        <td className="text-center">{m.frec_mensual}</td>
                        <td><input type="number" min={0} value={m.pob} onChange={e => setMed(m._i, 'pob', e.target.value)} /></td>
                        <td className="text-center">{Math.round(c.tot || 0)}</td>
                        <td><input type="number" min={0} value={m.costo_unitario} onChange={e => setMed(m._i, 'costo_unitario', e.target.value)} /></td>
                        <td style={{ fontWeight: 600, color: c.costo > 0 ? '#0d3b6e' : '#6c757d' }}>{cop(c.costo)}</td>
                      </tr>);
                    })}
                  </tbody>
                </table>
              </div>
            </>)}

            {/* TAB POBLACIÓN SUSCEPTIBLE */}
            {/* Alto FIJO (tabla-scroll, el mismo en todas las tablas): mismo alto que las demás pestañas */}
            {tab === 'sus' && (<>
              {/* Barra con el total de filas (misma ubicación que en las pestañas de servicios y medicamentos) */}
              <div className="d-flex py-2 align-items-center"><TotalFilas total={pobSus.length} /></div>
              <div className="tbl-scroll tabla-scroll">
                <table className="table table-hover s-tbl mb-0" style={{ minWidth: 1080 }}>
                  <thead><tr>
                    <th>Tipo</th><th>Identificación</th><th>Sexo</th><th>Fec. Nacimiento</th><th>Cód. Hab.</th>
                    <th>IPS Primaria</th><th>Depto.</th><th>Munici.</th><th>Régimen</th><th>Patología</th>
                    <th>Res. Creatinina</th><th>Fec. Creatinina</th><th>TFG</th><th>Estadio</th>
                  </tr></thead>
                  <tbody>
                    {pobSus.length === 0
                      ? <tr><td colSpan={14} className="text-center py-3 text-muted">Sin registros.</td></tr>
                      : pobSus.map((r, i) => (<tr key={i}>
                        <td>{r.tipo}</td><td>{r.identificacion}</td><td>{r.sexo}</td><td>{r.fecha_nacimiento}</td>
                        <td>{r.codigo_habilitacion}</td><td>{r.ips_primaria}</td><td>{r.departamento}</td>
                        <td>{r.municipio}</td><td className="text-center"><Regimen valor={r.regimen} /></td><td>{r.patologia}</td>
                        <td>{r.resultado_creatinina}</td><td>{r.fecha_creatinina}</td><td>{r.tfg}</td><td>{r.estadio}</td>
                      </tr>))}
                  </tbody>
                </table>
              </div>
            </>)}

            {/* TAB POBLACIÓN OBJETO */}
            {/* Alto FIJO (tabla-scroll, el mismo en todas las tablas): mismo alto que las demás pestañas */}
            {tab === 'obj' && (<>
              {/* Barra con el total de filas (misma ubicación que en las demás pestañas) */}
              <div className="d-flex py-2 align-items-center"><TotalFilas total={pobObj.length} /></div>
              <div className="tbl-scroll tabla-scroll">
                <table className="table table-hover s-tbl mb-0" style={{ minWidth: 780 }}>
                  <thead><tr>
                    <th>Tipo</th><th>Identificación</th><th>Sexo</th><th>Fec. Nacimiento</th><th>Cód. Hab.</th>
                    <th>IPS Primaria</th><th>Depto.</th><th>Munici.</th><th>Régimen</th><th>Estado</th>
                  </tr></thead>
                  <tbody>
                    {pobObj.length === 0
                      ? <tr><td colSpan={10} className="text-center py-3 text-muted">Sin registros.</td></tr>
                      : pobObj.map((r, i) => (<tr key={i}>
                        <td>{r.tipo}</td><td>{r.identificacion}</td><td>{r.sexo}</td><td>{String(r.fecha_nacimiento || '')}</td>
                        <td>{r.codigo_habilitacion}</td><td>{r.ips_primaria}</td><td>{r.departamento}</td>
                        <td>{r.municipio}</td><td className="text-center"><Regimen valor={r.regimen} /></td><td>{r.estado}</td>
                      </tr>))}
                  </tbody>
                </table>
              </div>
            </>)}
          </div>
        </div>
      )}

      {/* ═══ BARRA SUBMIT ═══
          Solo se muestra si hay alguna ACCIÓN (guardar / enviar). Si únicamente quedaría «Cancelar»
          (p. ej. Ver NT contratada o una NT que ya no se edita) se oculta: el botón «Volver» de
          arriba ya cumple esa función y el valor está en «TOTAL NT» del panel Resumen NT. */}
      {(!esEdicion
        || (enConcertacion && ntEditable)
        || (!soloLectura && !enConcertacion && ['EN_CREACION', 'DEVUELTA'].includes(nt?.estado))) && (
      <div className="sbar">
        <div className="text-dark small">
          <i className="fas fa-calculator me-1"></i>Valor NT{enConcertacion ? ` (${mesesCalc} ${mesesCalc === 1 ? 'mes' : 'meses'})` : ''}:{' '}
          <strong className="text-danger">{cop(totalView)}</strong>
        </div>
        <div className="ms-auto d-flex gap-2">
          <button className="btn btn-sm btn-outline-secondary" onClick={() => navigate(rutaVolver)}>
            <i className="fas fa-xmark me-1"></i>Cancelar
          </button>
          {/* Contrataciones: guardar los ajustes de la NT (solo mientras está pendiente, sin contrato) */}
          {/* Sin estilo en línea: el radio y el color #5F9EA0 vienen del tema (sontec.css) */}
          {enConcertacion && ntEditable && (
            <button className="btn btn-sm btn-success fw-bold"
                    onClick={onGuardarAjustes} disabled={proc} title="Guardar período y fase de la NT">
              {proc ? <><span className="spinner-border spinner-border-sm me-1"></span>Guardando…</>
                    : <><i className="fas fa-floppy-disk me-1"></i>Guardar ajustes</>}
            </button>
          )}
          {esEdicion ? (
            // "Enviar a concertación" es del rol de Proyección: no se muestra en la vista de Contrataciones
            !soloLectura && !enConcertacion && ['EN_CREACION', 'DEVUELTA'].includes(nt?.estado) && (
              <button className="btn btn-success flex-fill fw-bold" onClick={onEnviarConcertacion} disabled={proc}>
                <i className="fas fa-paper-plane me-1"></i>Enviar a concertación
              </button>
            )
          ) : (<>
            <button className="btn btn-warning flex-fill fw-bold" disabled={proc || !generado}
                    onClick={() => onGuardar(false)}>
              <i className="fas fa-floppy-disk me-1"></i>Guardar Nota Técnica
            </button>
            <button className="btn btn-success flex-fill fw-bold" disabled={proc || !generado}
                    onClick={() => onGuardar(true)}>
              <i className="fas fa-paper-plane me-1"></i>Enviar Nota Técnica
            </button>
          </>)}
        </div>
      </div>
      )}
      </>
      )}
    </div>
  );
}

/* Reconstruye los agregados (curso_vida/estadios/geo/tipo/totales/sexo) desde
   el detalle guardado de la NT (tablas hijas), para mostrarlos en edición. */
function construirPobDesdeDetalle(d) {
  const db = d.datos_basicos || {};
  const cv = {};
  (d.curso_vida || []).forEach(r => {
    cv[r.grupo_etareo] = { total: r.cantidad_total, dm: r.dm, hta: r.hta, mixtos: r.mixtos };
  });
  const est = {};
  (d.estadios || []).forEach(r => {
    const k = (r.patologia || '').toLowerCase();
    est[k] = { i: r.estadio_i, ii: r.estadio_ii, '3a': r.estadio_iiia, '3b': r.estadio_iiib,
      iv: r.estadio_iv, v: r.estadio_v, se: r.sin_estadio };
  });
  return {
    totales: { total: db.pob_total, susceptible: db.pob_susceptible, objeto: db.pob_objeto,
      estudiada: db.pob_estudiada, sin_estudio: db.pob_sin_estudio },
    geo: { u1: db.pob_u1_cabecera, u2: db.pob_u2_centro, r1: db.pob_r1_rural, r2: db.pob_r2_disperso },
    tipo: { indigena: db.pob_indigena, otro_grupo: db.pob_otro_grupo },
    sexo: { femenino: db.pob_femenino || 0, masculino: db.pob_masculino || 0 },
    curso_vida: cv, estadios: est,
  };
}
