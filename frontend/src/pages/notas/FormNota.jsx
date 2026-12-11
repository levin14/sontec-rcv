import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useParams, useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { detalleNota, previewNota, generarNota, actualizarNota, enviarConcertacion, guardarAjustesConcertacion,
         getConteos, descargarPoblacionExcel, guardarNT } from '../../api/notas';
import TablaPrestadores from '../../components/notas/TablaPrestadores';
import TablaServiciosNT, { TablaServicios } from '../../components/notas/TablaServiciosNT';
import TablaMedicamentosNT from '../../components/notas/TablaMedicamentosNT';
// Ítems sin tarifa (la NT nace con valores unitarios en 0): contador «N servicios y M medicamentos sin tarifa»
import { ContadorSinTarifa, sinTarifa } from '../../components/notas/SinTarifa';
import TablaPoblacionNT from '../../components/notas/TablaPoblacionNT';
import Regimen from '../../components/Regimen';
import { EDITABLE_EN, etiquetaEstado } from '../../utils/cicloNT';
import { useAuth } from '../../context/AuthContext';
import TotalFilas from '../../components/TotalFilas';
// Descarga con el nombre del backend (Código NT + código DANE del prestador) y aviso si falta el DANE
import { AVISO_SIN_DANE, guardarExcel } from '../../utils/descargaExcel';
// Campo de solo lectura (etiqueta + valor como texto) para los datos que no se editan
import CampoLectura from '../../components/CampoLectura';
// Cálculo ÚNICO de servicios (fórmulas de la plantilla NT_RCV)
import { calcularServicio, calcularMedicamento, totalMedicamentos } from '../../utils/calculoServicio';
// Columnas de medicamentos (las 14 de la Plantilla 2027 V2), las mismas de Editar NT y Concertación
import { EncabezadosMedicamentos, CeldasMedicamento, ANCHO_TABLA_MEDICAMENTOS,
         AvisosMedicamentos } from '../../components/notas/TablaMedicamentosNT';
import { OPCIONES_REGIMEN, regimenSelect } from '../../utils/regimen';
// Zona de la población: RURAL (R1, R2) / URBANA (U1, U2)
import { OPCIONES_ZONA_POBLACION, AYUDA_ZONA, ZONA_TODAS, zonaDeNT, zonaPrestadorSelect } from '../../utils/zona';

/* ════════════════════════════════════════════════════════════════════
   Nueva Nota Técnica RCV
     Servicio:     fórmulas de la Plantilla 2027 V2 (hoja NT_RCV) con la función ÚNICA calcularServicio
                   (utils/calculoServicio.js): K Frec. uso = MIN(P; REDONDEAR.MAS(P / divisor)) ·
                   L Interv. anual = K × Población · M Interv. mensual = L / P ·
                   O Valor total = Valor unitario (tarifa por CUPS) × L (V2 =N*L)
     Medicamento:  función ÚNICA calcularMedicamento: Tot.Mes = frec. mensual × población ·
                   Tot.Período = Tot.Mes × P · Costo período = Tot.Período × costo unitario
     Total NT = Σ Valor total de servicios + Σ Costo período de medicamentos (VALOR CONTRATADO de la
                V2: =SUM(O…) de servicios + =SUM(N…) de medicamentos)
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
  const { puede } = useAuth();
  const esEdicion = !!id;
  // ?ver=1 → abrir la NT en modo SOLO LECTURA (botón «Ver NT»); ver «MODO ÚNICO» más abajo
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
  // Resultado ANTERIOR a «Calcular» ({ meses, total }) para mostrar la comparación en el Resumen NT
  const [calcPrevio, setCalcPrevio] = useState(null);
  const [modalidad, setModalidad] = useState('Cápita');   // Cápita | PGP
  const [fase, setFase] = useState('Tratamiento');
  const [msg, setMsg] = useState('');
  const [proc, setProc] = useState(false);
  const [tab, setTab] = useState('svc');

  // ── Datos calculados (preview) ──
  const [prestador, setPrestador] = useState({ razon_social: '', nit: '', codigo_habilitacion: '', departamento: '', municipio: '' });
  // Régimen de la NT (select S / C): filtra la población, igual que la modalidad de pago
  const [regimen, setRegimen] = useState('Subsidiado');
  // Zona de la población (TODAS = sin filtro · RURAL → R1, R2 · URBANA → U1, U2): filtra igual que el
  // régimen. Se precarga con la zona del prestador (prestadores.zona).
  const [zona, setZona] = useState(ZONA_TODAS);
  const [pob, setPob] = useState(null);               // totales/geo/tipo/sexo/curso_vida/estadios
  const [svcRows, setSvcRows] = useState([]);          // servicios editables
  const [medRows, setMedRows] = useState([]);          // medicamentos (costo unitario editable)
  const [avisosMed, setAvisosMed] = useState([]);      // avisos del cálculo de población de medicamentos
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
  // Total de servicios que informa la tabla (Σ Costo total) en edición / Concertación
  const [svcTotalEd, setSvcTotalEd] = useState(null);
  // Conteo de filas que suman (vigentes) y que no (excluidas en Concertación / marcadas)
  const [cntSvc, setCntSvc] = useState(null);
  const [cntMed, setCntMed] = useState(null);
  const onTotalServiciosEd = useCallback((t, c) => { setSvcTotalEd(t); if (c) setCntSvc(c); }, []);
  // Total de medicamentos que informa la tabla (con los cambios pendientes)
  const [medTotalEd, setMedTotalEd] = useState(null);
  const onTotalMedicamentosEd = useCallback((t, c) => { setMedTotalEd(t); if (c) setCntMed(c); }, []);

  // ── Ajustes PENDIENTES de Editar NT (se persisten juntos con «Guardar») ──
  //   svc / med: ids marcados para eliminar (población y costo unitario de medicamentos no se editan:
  //   vienen de la Base de Medicamentos y del catálogo)
  //   svcRest / medRest (Concertación): filas YA excluidas que se marcan para volver a incluir
  //   En Concertación svc / med son EXCLUSIONES locales (no tocan la versión de Proyección).
  const PEND_VACIO = { svc: [], med: [], svcRest: [], medRest: [] };
  const [pend, setPend] = useState(PEND_VACIO);
  const [recarga, setRecarga] = useState(0);   // al cambiar, las tablas vuelven a leer de la BD
  const nPendientes = pend.svc.length + pend.med.length + pend.svcRest.length + pend.medRest.length;
  const hayPendientes = nPendientes > 0;
  const marcar = useCallback((tipo, id, si) => setPend(p => ({
    ...p, [tipo]: si ? [...new Set([...p[tipo], id])] : p[tipo].filter(x => x !== id),
  })), []);
  // Conteos de población en vivo (de la pestaña Susceptible) para el Resumen NT
  const onConteosSus = useCallback((c) => {
    if (!c) return;
    setPob(prev => prev ? {
      ...prev,
      totales: { ...prev.totales, total: c.total, susceptible: c.susceptible, objeto: c.objeto },
      sexo: { femenino: c.femenino, masculino: c.masculino },
    } : prev);
  }, []);

  // (Los filtros de la tabla de servicios viven en el componente compartido TablaServicios)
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
        setZona(zonaDeNT(db));                   // la NT no guarda la zona: se deduce de U1/U2/R1/R2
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

  // Descarga del Excel de la NT (Plantilla 2027 V2: hoja NT_RCV + hojas de población).
  // El backend lo arma con lo GUARDADO: en Concertación, la versión de Concertación (tarifas asignadas
  // por CUPS, sin los servicios / medicamentos excluidos, valores del período guardado). Las tarifas por
  // CUPS se guardan al asignarlas, pero las exclusiones, restauraciones y el período quedan PENDIENTES
  // hasta «Guardar ajustes»: si los hay, se ofrece guardarlos antes de descargar para que el Excel
  // refleje lo que se ve en pantalla (si no se aceptan, no se descarga un archivo desactualizado).
  async function onDescargarExcel() {
    const periodoPendiente = Number(periodo) !== periodoGuardado;
    if (enConcertacion && ntEditable && (hayPendientes || periodoPendiente)) {
      const nExc = pend.svc.length + pend.med.length, nRest = pend.svcRest.length + pend.medRest.length;
      const cambios = [
        nExc ? `${nExc} exclusión(es)` : '',
        nRest ? `${nRest} restauración(es)` : '',
        periodoPendiente ? `período ${periodo} m (guardado: ${periodoGuardado} m)` : '',
      ].filter(Boolean).join(' · ');
      const ok = window.confirm(`Hay ajustes de Concertación sin guardar: ${cambios}.\n\n`
        + 'El Excel se genera con la versión GUARDADA (tarifas asignadas, sin los servicios excluidos '
        + 'y con los totales recalculados).\n\n¿Guardar los ajustes y descargar?');
      if (!ok) return;
      if (!(await onGuardarAjustes({ silencioso: true }))) return;   // si no se guardó, no se descarga
    }
    // Editar NT (① Proyección): lo mismo con los servicios / medicamentos marcados para eliminar, que
    // solo se aplican con «Guardar»
    if (modo === 'editar' && hayPendientes) {
      const nElim = pend.svc.length + pend.med.length;
      const cambios = nElim ? `${nElim} eliminación(es)` : '';
      const ok = window.confirm(`Hay cambios de la NT sin guardar: ${cambios}.\n\n`
        + 'El Excel se genera con la versión GUARDADA (sin los servicios eliminados y con los totales '
        + 'recalculados).\n\n¿Guardar la NT y descargar?');
      if (!ok) return;
      if (!(await onGuardarNT({ silencioso: true }))) return;         // si no se guardó, no se descarga
    }
    setDescargando(true);
    try {
      const resp = await descargarPoblacionExcel(id);
      // Nombre que envía el backend, ej. "NT-RCCVM-20270001-52356.xlsx" (Código NT + código DANE del
      // municipio del prestador); sin código DANE llega sin el sufijo y se avisa
      const { sinDane } = guardarExcel(resp, `${nt?.codigo_nt || `NT-${id}`}.xlsx`);
      setMsg(sinDane ? AVISO_SIN_DANE : '');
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
  // Toma depto/municipio/prestador directamente de la fila seleccionada. La modalidad de pago
  // se elige en el formulario de la NT (se quitó el filtro «Modalidad Pago» de la tabla).
  function onCrearNT(p) {
    setZona(zonaPrestadorSelect(p.zona));   // zona del prestador (TODAS si no tiene)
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
    // «Volver» es la forma de salir SIN guardar: si hay ajustes pendientes, se confirma descartarlos
    if (hayPendientes && !window.confirm('Hay cambios sin guardar en la NT. ¿Salir y descartarlos?')) return;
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
      // La población se filtra además por el régimen, la zona y la modalidad de pago seleccionados
      const r = await previewNota({ filtros: { ...filtros, regimen, zona, modalidad_pago: modalidad }, periodo_meses: Number(periodo) });
      if (!r.success) { setMsg(r.message); return; }
      const d = r.data;
      // Si no hay población pendiente, avisar y no continuar
      if (d.sin_datos || (d.totales?.susceptible || 0) === 0) {
        setMsg(`No hay población pendiente por asignar para generar la NT (prestador con régimen `
          + `${regimen === 'Contributivo' ? 'C' : 'S'}, zona ${zona} y modalidad ${modalidad}): `
          + 'ya tiene Código NT o no está cargada.');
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
      // Servicios: población esperada del cálculo COUNTIFS; VALOR UNITARIO en 0 (se asigna con
      // «Actualizar tarifas» de Modificar Tecnologías; ya no se toma del catálogo)
      setSvcRows((d.servicios || []).map(s => ({
        id: s.id, patologia: s.patologia, estadio: s.estadio, codigo_cups: s.codigo_cups,
        descripcion: s.descripcion, desc_agrupador: s.desc_agrupador, frec_gpc: s.frec_gpc,
        servicios_habilitados: Number(s.servicios_habilitados ?? 1),
        pob: Number(d.pob_por_servicio?.[s.id] ?? d.totales?.objeto ?? 0),
        tarifa: 0,
      })));
      // Medicamentos: POBLACION = registros de la Base de Medicamentos con su CUMS para el prestador,
      // departamento, municipio y modalidad (0 si no aparece); COSTO UNITARIO en 0 (Actualizar tarifas)
      setAvisosMed(d.advertencias_medicamentos || []);
      setMedRows((d.medicamentos || []).map(m => ({
        id: m.id, codigo_cum: m.codigo_cum, codigo_atc: m.codigo_atc, nombre: m.nombre,
        principio_activo: m.principio_activo, forma_farmaceutica: m.forma_farmaceutica,
        concentracion: m.concentracion, via_administracion: m.via_administracion,
        frec_diaria: Number(m.frec_diaria) || 0, frec_mensual: Number(m.frec_mensual) || 0,
        pob: Number(d.pob_por_medicamento?.[m.id] ?? 0), costo_unitario: 0,
      })));
      setPobSus(d.pob_susceptible || []);
      setPobObj(d.pob_objeto || []);
      setGenerado(true);
      window.alert(
        `✅ Datos calculados correctamente.\n\n` +
        `• Población total:        ${num(d.totales?.total)}\n` +
        `• Población susceptible:  ${num(d.totales?.susceptible)}\n` +
        `• Población objeto:       ${num(d.totales?.objeto)}\n\n` +
        ((d.advertencias_medicamentos || []).length
          ? `⚠️ ${d.advertencias_medicamentos.join('\n⚠️ ')}\n\n` : '') +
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
    // La NT nueva nace sin tarifas: al enviarla se ADVIERTE (no se bloquea)
    const avisoTarifas = `⚠️ La NT se guarda sin tarifas: ${svcRows.length.toLocaleString('es-CO')} servicio(s) y `
      + `${medRows.length.toLocaleString('es-CO')} medicamento(s) con valor unitario $0. Asígnelas en `
      + 'Modificar Tecnologías › Actualizar tarifas.\n\n';
    if (!window.confirm(enviar
      ? avisoTarifas + '¿Enviar la Nota Técnica? Quedará disponible para concertación.'
      : '¿Guardar la Nota Técnica con los valores actuales?')) return;
    guardando.current = true;
    setProc(true); setMsg('');
    try {
      const payload = {
        filtros: { ...filtros, regimen, zona, modalidad_pago: modalidad },
        periodo_meses: Number(periodo), modalidad_pago: modalidad,
        // Servicios: solo la población (el VALOR UNITARIO lo pone el backend en 0)
        servicios: svcRows.map(s => ({ id_catalogo: s.id, poblacion: Math.round(s.pob) })),
        // Medicamentos: no se envían; el backend calcula la población (Base de Medicamentos) y deja el
        // costo unitario en 0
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
      if (ap.success) {
        // + población (Base de Medicamentos) y costo unitario (catálogo) de medicamentos recalculados, y avisos
        const avisos = ap.data.advertencias_medicamentos || [];
        window.alert(`✅ ${ap.data.resumen}`
          + (ap.data.medicamentos ? '\nMedicamentos: población y costo unitario recalculados (base de medicamentos y catálogo) '
            + `(${ap.data.medicamentos.actualizados} actualizados, ${ap.data.medicamentos.agregados} agregados).` : '')
          + (avisos.length ? `\n\n⚠️ ${avisos.join('\n⚠️ ')}` : ''));
        detalleNota(id).then(r => r.success && setNt(r.data));
        setRecarga(n => n + 1);   // las tablas muestran la población actualizada (los pendientes se conservan)
      }
      else setMsg(ap.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setProc(false); }
  }

  // ───────────────────── Calcular (vista de Contrataciones) ─────────────────────
  // Simula el valor para el Período (m) elegido, sin guardar: la tabla de servicios recalcula sus filas
  // con la función ÚNICA (K = MIN(P; REDONDEAR.MAS(P / divisor)), L, M y Valor total O = N × L) para
  // esos meses. El TOTAL suma SOLO las filas vigentes de la versión de Concertación: sin los
  // servicios / medicamentos excluidos (guardados o marcados). Los medicamentos suman su costo del
  // período (también se recalcula con esos meses). Al «Guardar ajustes», el backend
  // recalcula con las mismas fórmulas y las mismas exclusiones, así que el valor guardado coincide.
  // El período se lee del estado del select (controlado: onChange → setPeriodo), es decir, el valor
  // que se ve en nt-periodo al hacer clic. Las tablas reciben mesesCalc y recalculan sus filas.
  function onCalcular() {
    const meses = Number(periodo) || 12;
    // Guarda el resultado anterior para compararlo: con REDONDEAR.MAS, varios períodos dan el MISMO
    // valor (p. ej. 10, 11 y 12 meses si no hay servicios MENSUALES) y sin la comparación parecía
    // que «Calcular» no hacía nada.
    if (meses !== mesesCalc) setCalcPrevio({ meses: mesesCalc, total: totalView });
    setMesesCalc(meses);
  }

  // ───────────────────── Guardar ajustes (vista de Contrataciones) ─────────────────────
  // Persiste período (meses a contratar) y fase de la NT actual; el backend recalcula
  // el valor de la NT para ese período. Los servicios/medicamentos se guardan por fila.
  // silencioso: sin el mensaje de confirmación (lo usa la descarga del Excel). Devuelve true si se guardó.
  async function onGuardarAjustes({ silencioso = false } = {}) {
    setProc(true); setMsg('');
    try {
      // Además del período y la fase, las EXCLUSIONES / RESTAURACIONES de servicios y medicamentos
      // (solo en Concertación: la versión de Proyección no cambia y se restaura si la NT se devuelve)
      const r = await guardarAjustesConcertacion(id, {
        periodo_meses: Number(periodo), fase_atencion: fase,
        excluir_servicios: pend.svc, excluir_medicamentos: pend.med,
        restaurar_servicios: pend.svcRest, restaurar_medicamentos: pend.medRest,
      });
      if (r.success) {
        setMesesCalc(Number(periodo));        // los totales quedan calculados con lo guardado
        setCalcPrevio(null);
        setPend(PEND_VACIO); setSvcTotalEd(null); setMedTotalEd(null);
        setRecarga(n => n + 1);               // las tablas leen las exclusiones guardadas
        const d = r.data;
        const exc = (d.excluidos_svc || d.excluidos_med || d.restaurados_svc || d.restaurados_med)
          ? `\nExcluidos: ${d.excluidos_svc || 0} servicio(s), ${d.excluidos_med || 0} medicamento(s) · `
            + `Restaurados: ${d.restaurados_svc || 0} servicio(s), ${d.restaurados_med || 0} medicamento(s)` : '';
        if (!silencioso) {
          window.alert(`✅ ${r.message}\nPeríodo: ${d.periodo_meses} mes(es) · Valor NT: ${cop(d.valor_nota_tecnica)}${exc}`);
        }
        // Recarga la NT y su resumen guardado (el backend recalculó los valores del nuevo período)
        detalleNota(id).then(x => {
          if (!x.success) return;
          setNt(x.data);
          const sv = Number(x.data.valor_total_servicios || 0), md = Number(x.data.valor_total_medicamentos || 0);
          setResumenEd({ valor_total_servicios: sv, valor_total_medicamentos: md, valor_total: sv + md });
        });
        return true;
      }
      setMsg(r.message || 'No se pudieron guardar los ajustes.');
      return false;
    } catch (e) {
      setMsg('No se pudieron guardar los ajustes: ' + (e.response?.data?.message || e.message));
      return false;
    } finally { setProc(false); }
  }

  // ───────────────────── Guardar (Editar NT, ① Proyección) ─────────────────────
  // Persiste TODOS los ajustes pendientes de la vista en una sola transacción del backend (eliminar
  // servicios / medicamentos), que además recalcula los costos (Resumen NT) y registra la auditoría.
  // Devuelve true si se guardó.
  // silencioso: sin el mensaje de confirmación (lo usa la descarga del Excel).
  async function onGuardarNT({ silencioso = false } = {}) {
    setProc(true); setMsg('');
    try {
      const r = await guardarNT(id, { eliminar_servicios: pend.svc, eliminar_medicamentos: pend.med });
      if (!r.success) { setMsg(r.message); return false; }
      setPend(PEND_VACIO); setSvcTotalEd(null); setMedTotalEd(null);
      setResumenEd({ valor_total_servicios: r.data.valor_total_servicios,
                     valor_total_medicamentos: r.data.valor_total_medicamentos, valor_total: r.data.valor_total });
      setRecarga(n => n + 1);                     // las tablas leen lo guardado
      const d = r.data;
      if (!silencioso) {
        window.alert(`✅ ${r.message}\nServicios eliminados: ${d.servicios_eliminados} · Medicamentos eliminados: `
          + `${d.medicamentos_eliminados}\n`
          + `Valor NT: ${cop(d.valor_total)}`);
      }
      return true;
    } catch (e) { setMsg(e.response?.data?.message || e.message); return false; }
    finally { setProc(false); }
  }

  // (Se quitó onEnviarConcertacion: el envío a concertación SOLO se hace desde el listado de
  //  Notas Técnicas RCV, con el modal de confirmación que muestra el detalle de la NT)

  // ───────────────────── Cálculos en vivo ─────────────────────
  // Servicios: función ÚNICA (K, L, M y Valor total O = N × L de la V2)
  const svcCalc = useMemo(() => svcRows.map(s => calcularServicio({
    periodo, periodicidad: s.frec_gpc, poblacion: s.pob, valorUnitario: s.tarifa,
  })), [svcRows, periodo]);

  // Medicamentos: función ÚNICA (J, K, M y N de la V2)
  const medCalc = useMemo(() => medRows.map(m => calcularMedicamento({
    poblacion: m.pob, frecMensual: m.frec_mensual, costoUnitario: m.costo_unitario, periodo,
  })), [medRows, periodo]);

  // Totales como la V2: Σ Valor total (servicios, O592) + Σ Costo período (medicamentos, N687)
  const totSvc = useMemo(() => svcCalc.reduce((a, c) => a + c.valor_total, 0), [svcCalc]);
  // Σ N de la V2, redondeado a pesos una sola vez (como el backend)
  const totMed = useMemo(() => totalMedicamentos(medCalc.map(c => c.costo_periodo)), [medCalc]);
  const totalNT = totSvc + totMed;

  // Edición: servicios = Σ Valor total que informa la tabla (en Concertación, para los meses simulados);
  // medicamentos = Σ Costo período que informa su tabla (también para los meses simulados)
  const totSvcEd = svcTotalEd ?? Number(resumenEd?.valor_total_servicios || 0);
  // Medicamentos: lo que informa la tabla (con cambios pendientes); si aún no informa, lo guardado
  const totMedEd = medTotalEd ?? Number(resumenEd?.valor_total_medicamentos || 0);
  const totSvcView = esEdicion ? totSvcEd : totSvc;
  const totMedView = esEdicion ? totMedEd : totMed;
  const totalView = totSvcView + totMedView;

  // ── Concertación: estado del «Calcular» ──
  // El select cambió pero aún no se pulsó «Calcular»: la tabla y el Resumen siguen con mesesCalc
  const periodoSinCalcular = enConcertacion && Number(periodo) !== mesesCalc;
  const nExcluidos = (cntSvc?.fuera || 0) + (cntMed?.fuera || 0);
  // Valor GUARDADO de la NT (el que muestran el listado de Concertación y el contrato). Si, para el
  // mismo período y sin cambios pendientes, no coincide con Σ Valor total de las filas, se avisa:
  // la NT se guardó con otras fórmulas o tarifas y «Guardar ajustes» lo recalcula con la V2.
  const periodoGuardado = Number(nt?.datos_basicos?.periodo_meses) || 12;
  const valorGuardado = Number(nt?.valor_total_servicios || 0) + Number(nt?.valor_total_medicamentos || 0);
  const guardadoDistinto = enConcertacion && nt && svcTotalEd !== null && !hayPendientes
    && mesesCalc === periodoGuardado && Math.abs(valorGuardado - totalView) >= 1;
  // Opciones del select: 1 a 12 meses, o hasta el período guardado si es mayor (contrato de más de
  // 12 meses: PERIODO = DATEDIF). Sin esto el select mostraba «1» mientras se calculaba con otro valor.
  const maxPeriodo = Math.max(12, periodoGuardado);

  // Filtros de las tablas
  // Filas para la tabla compartida: «pob» (población calculada al generar) = Pob.Esp.
  const svcFilas = useMemo(() => svcRows.map(s => ({ ...s, poblacion_esperada: s.pob })), [svcRows]);

  const medVis = useMemo(() => medRows.map((m, i) => ({ ...m, _i: i })).filter(m =>
    !fMed || (`${m.codigo_cum}${m.codigo_atc || ''}${m.nombre}${m.principio_activo}`).toLowerCase().includes(fMed.toLowerCase())
  ), [medRows, fMed]);

  // (Se quitaron setSvc y setMed: en Nueva NT ni la tarifa de servicios ni la población / costo
  //  unitario de medicamentos se editan)

  // ═══ MODO ÚNICO de la pantalla (una sola vista para crear, editar, revisar y ver la NT) ═══
  //   · 'nueva'        → /notas/nueva
  //   · 'concertacion' → /notas/:id?origen=concertacion («Revisar» de Concertación)
  //   · 'editar'       → /notas/:id, SOLO si la NT está en ① Proyección (En proyección / Devuelta)
  //                      y el usuario tiene permiso de editar NT
  //   · 'ver'          → /notas/:id?ver=1, o una NT que ya avanzó de etapa (aunque se abra sin ?ver=1),
  //                      o sin permiso de edición: SOLO LECTURA
  // Bloqueo por ETAPA del ciclo de vida: el backend aplica la misma regla en cada endpoint.
  const editableProyeccion = EDITABLE_EN.PROYECCION.includes(nt?.estado) && puede('nt_cv', 'editar');
  const modo = !esEdicion ? 'nueva'
    : enConcertacion ? 'concertacion'
    : (!soloLectura && editableProyeccion) ? 'editar' : 'ver';
  const ntEditable = modo === 'nueva' || modo === 'editar'
    || (modo === 'concertacion' && EDITABLE_EN.CONCERTACION.includes(nt?.estado));
  // Título según el modo (antes «Editar NT» también en «Ver NT», lo que confundía)
  const tituloModo = { nueva: 'Nueva Nota Técnica RCV', editar: 'Editar NT', ver: 'Ver NT',
                       concertacion: ntEditable ? 'Revisar NT' : 'Ver NT' }[modo];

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
          {esEdicion ? `${tituloModo} · ${nt?.codigo_nt || ''}` : tituloModo}
          {esEdicion && nt?.estado ? ` · ${etiquetaEstado(nt.estado)}` : ''}
          {/* Distintivo de solo lectura, para que «Ver NT» no se confunda con «Editar NT» */}
          {esEdicion && nt && !ntEditable && (
            <span className="badge bg-secondary-subtle text-secondary border ms-2 align-middle" style={{ fontSize: '.7rem' }}>
              <i className="fas fa-lock me-1"></i>Solo lectura</span>)}
        </h5>
        {/* (El número de contrato ahora se muestra en el campo "N.º Contrato" del formulario) */}
        <div className="ms-auto d-flex align-items-center gap-2">
          {/* Acción de cálculo de la NT (antes al final de la fila de condiciones):
              Contrataciones → Calcular · Proyección → Actualizar datos · Nueva NT → Generar NT */}
          {/* (Concertación: «Calcular» se movió a la barra inferior, a la izquierda de «Guardar ajustes») */}
          {enConcertacion ? null : esEdicion ? (modo === 'editar' && (
            // «Actualizar datos»: solo en modo Editar (① Proyección). En «Ver NT» no se muestra.
            <button type="button" className="btn btn-sm btn-warning"
                    onClick={onActualizar} disabled={proc} title="Actualizar datos">
              <i className="fas fa-rotate me-1"></i>{proc ? '…' : 'Actualizar datos'}
            </button>
          )) : filtros && (
            <button type="button" className="btn btn-sm btn-primary" onClick={onGenerar} disabled={proc}>
              <i className="fas fa-bolt me-1"></i>{proc ? 'Calculando…' : 'Generar NT'}
            </button>
          )}
          {/* Descargar Excel de población (susceptible + objeto) — en vista de NT existente */}
          {esEdicion && (
            <button className="btn btn-sm btn-outline-success" onClick={onDescargarExcel} disabled={descargando || proc}
                    title={enConcertacion
                      ? 'Plantilla 2027 V2 con la versión de Concertación: tarifas asignadas, sin los servicios excluidos'
                      : 'Plantilla 2027 V2 con los servicios, medicamentos y población de la NT'}>
              {descargando
                ? <><span className="spinner-border spinner-border-sm me-1"></span>Generando…</>
                : <><i className="fas fa-file-excel me-1"></i>Descargar NT-RCCVM (Excel)</>}
            </button>
          )}
          <button className="btn btn-sm btn-outline-secondary" onClick={volver}
                  title={(!esEdicion && filtros) || vieneDeNueva ? 'Volver a la lista de prestadores' : undefined}>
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
                 Prestador 1/4 + NIT, Código, Departamento, Municipio, Zona y Fase 1/8 cada uno
                 (.nt-col-8) = 100 %. La fila 2 usa las mismas medidas para quedar alineada.
                 En móvil cada campo ocupa media fila (col-6). ── */}
          <div className="row g-2">
            <div className="col-12 col-md-3">
              <CampoLectura etiqueta="Prestador NT" requerido valor={prestador.razon_social}
                            vacio="Se completará al generar…" />
            </div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="NIT Prestador" valor={prestador.nit} /></div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Código Habilitación" valor={prestador.codigo_habilitacion} /></div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Departamento" valor={prestador.departamento} /></div>
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Municipio" valor={prestador.municipio} /></div>
            {/* Zona, a la derecha de Municipio: se precarga con la zona del prestador (TODAS por
                defecto) y filtra la población por base_pob_suceptible.zona (RURAL → R1, R2 · URBANA →
                U1, U2 · TODAS = sin filtro). Se combina con prestador, régimen y modalidad; si cambia,
                hay que volver a generar. Bloqueada en una NT ya creada (muestra la zona de su población). */}
            {/* En una NT ya creada (cualquier modo) es texto: la zona no se cambia después de crearla */}
            <div className="col-6 nt-col-8">{esEdicion
              ? <CampoLectura etiqueta="Zona" valor={zona} title={AYUDA_ZONA[zona]} />
              : <><label className="form-label" htmlFor="nt-zona">Zona</label>
                  <select id="nt-zona" className="form-select form-select-sm" value={zona}
                          title={AYUDA_ZONA[zona]}
                          onChange={e => { setZona(e.target.value); setGenerado(false); setPob(null); }}>
                    {OPCIONES_ZONA_POBLACION.map(z => <option key={z} value={z}>{z}</option>)}
                  </select></>}
            </div>
            {/* Fase de atención, a la derecha de Zona: solo consulta (texto). Se sigue enviando el
                valor actual al generar / actualizar la NT y en los ajustes de Concertación. */}
            <div className="col-6 nt-col-8"><CampoLectura etiqueta="Fase Atención" valor={fase} /></div>
          </div>

          {/* ── Fila 2: contrato, régimen, período y modalidad.
                 N.º contrato 1/4 (bajo Prestador) + Fecha inicio, Fecha fin, Régimen, Período y Modalidad
                 1/8 cada uno (alineados bajo NIT, Código, Departamento, Municipio y Zona). Los bloqueos por
                 etapa no cambian: Régimen, Período y Modalidad se bloquean en una NT ya creada (salvo
                 Período en Concertación). ── */}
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
            {/* Régimen, a la derecha de Fecha fin: select con S y C (el valor enviado es el nombre
                completo, que es como lo guarda la carga de población). Filtra la población igual que
                Modalidad Pago; si cambia, hay que volver a generar. Bloqueado en una NT ya creada. */}
            {/* En una NT ya creada es texto (S / C; vacío si es un régimen antiguo distinto de S/C) */}
            <div className="col-6 nt-col-8">{esEdicion
              ? <CampoLectura etiqueta="Régimen" centrado title={regimen || undefined}
                              valor={OPCIONES_REGIMEN.find(o => o.valor === regimen)?.etiqueta} />
              : <><label className="form-label" htmlFor="nt-regimen">Régimen</label>
                  <select id="nt-regimen" className="form-select form-select-sm" value={regimen}
                          title={regimen} onChange={e => { setRegimen(e.target.value); setGenerado(false); setPob(null); }}>
                    {!regimen && <option value="">—</option>}
                    {OPCIONES_REGIMEN.map(o => <option key={o.valor} value={o.valor}>{o.etiqueta}</option>)}
                  </select></>}
            </div>
            {/* Período, a la derecha de Fecha fin: meses de la NT (1 a 12). Editable al crear la NT y
                en Concertación (meses a contratar) */}
            {/* Editar / Ver: texto (el período solo se cambia al crear y en Concertación) */}
            <div className="col-6 nt-col-8">{esEdicion && !enConcertacion
              ? <CampoLectura etiqueta="Período (m)" valor={periodo} centrado title="Meses de la nota técnica" />
              : <><label className="form-label" htmlFor="nt-periodo">Período (m)</label>
                  <select id="nt-periodo" className="form-select form-select-sm" value={periodo}
                          title={enConcertacion ? 'Meses a contratar' : 'Meses de la nota técnica'}
                          onChange={e => setPeriodo(Number(e.target.value))}>
                    {Array.from({ length: maxPeriodo }, (_, i) => i + 1).map(m => <option key={m} value={m}>{m}</option>)}
                  </select></>}
            </div>
            {/* Modalidad, a la derecha de Período: solo Cápita y PGP. Además filtra la población por
                ModalidadPago. Bloqueada en una NT ya creada. */}
            {/* En una NT ya creada es texto */}
            <div className="col-6 nt-col-8">{esEdicion
              ? <CampoLectura etiqueta="Modalidad Pago" valor={modalidad} />
              : <><label className="form-label" htmlFor="nt-modalidad">Modalidad Pago</label>
                  <select id="nt-modalidad" className="form-select form-select-sm" value={modalidad}
                          onChange={e => { setModalidad(e.target.value); setGenerado(false); setPob(null); }}>
                    <option value="Cápita">Cápita</option>
                    <option value="PGP">PGP</option>
                  </select></>}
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
                    {/* Tipo de población: solo Indígena y No indígena (antes «Otro grupo poblacional»;
                        el dato sigue siendo tipo.otro_grupo) (celdas 3-4 vacías) */}
                    <tr><td className="geo-lbl">U1 – Cabecera</td><td className="geo-val">{geo.u1 || 0}</td>
                        <td className="geo-lbl">Indígena</td><td className="geo-val">{tipo.indigena || 0}</td></tr>
                    <tr><td className="geo-lbl">U2 – Centro</td><td className="geo-val">{geo.u2 || 0}</td>
                        <td className="geo-lbl">No indígena</td><td className="geo-val">{tipo.otro_grupo || 0}</td></tr>
                    <tr><td className="geo-lbl">R1 – Resto Rural</td><td className="geo-val">{geo.r1 || 0}</td>
                        <td colSpan={2}></td></tr>
                    <tr><td className="geo-lbl">R2 – Disperso</td><td className="geo-val">{geo.r2 || 0}</td>
                        <td colSpan={2}></td></tr>
                  </tbody>
                </table>
                <table className="table table-bordered geo-tbl mb-0" style={{ borderTop: '2px solid #3d4a5c' }}>
                  <thead><tr><th colSpan={4} style={{ background: '#3d4a5c', color: '#fff', fontSize: '.63rem', textTransform: 'uppercase', padding: '3px 8px' }}>Resumen Poblacional</th></tr></thead>
                  {/* Sin el indicador «Total» (no se necesita en el resumen). Quedan 6 indicadores en 3 filas
                      completas, por pares: Susceptible | Objeto · Estudiada | Sin Estudio · F | M.
                      (totales.total se sigue recibiendo: lo usa el aviso de confirmación de «Generar».) */}
                  <tbody>
                    <tr><td className="geo-lbl">Susceptible</td><td className="geo-val"><span className="badge bg-info text-dark">{num(tot.susceptible)}</span></td>
                        <td className="geo-lbl">Objeto</td><td className="geo-val"><span className="badge bg-success">{num(tot.objeto)}</span></td></tr>
                    <tr><td className="geo-lbl">Estudiada</td><td className="geo-val">{num(tot.estudiada)}</td>
                        <td className="geo-lbl">Sin Estudio</td><td className="geo-val">{num(tot.sin_estudio)}</td></tr>
                    <tr><td className="geo-lbl" style={{ color: '#d63384', fontWeight: 700 }}>F (Femenino)</td><td className="geo-val"><span className="badge" style={{ background: '#d63384' }}>{num(sexo.femenino)}</span></td>
                        <td className="geo-lbl" style={{ color: '#0d6efd', fontWeight: 700 }}>M (Masculino)</td><td className="geo-val"><span className="badge bg-primary">{num(sexo.masculino)}</span></td></tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Resumen NT (costos): TAMAÑO FIJO. Ancho fijo y alto = el de las tarjetas vecinas (mínimo
              fijo): su contenido no lo agranda; los avisos de Concertación se desplazan dentro. */}
          <div className="col-auto resumen-nt-col">
           <div className="resumen-nt-caja">
            <div className="nt-section resumen-nt">
              <div className="nt-sh" style={{ background: '#3d4a5c', color: '#fff' }}><i className="fas fa-calculator me-1"></i>Resumen NT</div>
              <div className="nt-sb resumen-nt-cuerpo" style={{ background: '#f8f9fa' }}>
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
                {/* Avisos (Concertación): zona con desplazamiento, no cambia el tamaño del Resumen */}
                {enConcertacion && (<div className="resumen-nt-notas">
                  <span className="text-muted">
                    {/* Avisos RESUMIDOS (el detalle va en el title): período, filas que suman, sin tarifa
                        y comparación con el cálculo anterior */}
                    <span title={`Calculado para ${mesesCalc} mes(es)`}>
                      <i className="fas fa-calendar-days me-1"></i>{mesesCalc} {mesesCalc === 1 ? 'mes' : 'meses'}</span>
                    {cntSvc && <span title="Servicios / medicamentos vigentes (los excluidos no suman)">
                      {' · '}{cntSvc.vigentes} serv.{cntMed?.vigentes ? ` · ${cntMed.vigentes} med.` : ''}
                      {nExcluidos > 0 && ` · ${nExcluidos} excl.`}</span>}
                    {/* (Ítems sin tarifa: contador general en el encabezado «Servicios, Tecnologías y Medicamentos») */}
                    {calcPrevio && !periodoSinCalcular && (
                      <span title={Math.round(calcPrevio.total) === Math.round(totalView)
                        ? 'Mismo valor: la frecuencia de uso se redondea hacia arriba según la periodicidad' : undefined}>
                        <br />Antes ({calcPrevio.meses} m): {cop(calcPrevio.total)}
                        {Math.round(calcPrevio.total) === Math.round(totalView) && ' · igual'}</span>)}
                  </span>)}
                {/* El select ya tiene otro período, pero los valores siguen calculados con el anterior */}
                {periodoSinCalcular && (
                  <span className="text-warning-emphasis">
                    <i className="fas fa-triangle-exclamation me-1"></i>Período elegido: {periodo} m. Pulse «Calcular».
                  </span>)}
                {guardadoDistinto && (
                  <span className="text-danger"
                        title="El listado de Concertación muestra el valor guardado; el cálculo usa las fórmulas V2 con las tarifas actuales de las filas">
                    <i className="fas fa-circle-exclamation me-1"></i>Valor guardado: {cop(valorGuardado)}
                    {ntEditable ? ' · «Guardar ajustes» lo actualiza' : ''}
                  </span>)}
                </div>)}
              </div>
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
          <div className="nt-sh"><i className="fas fa-table-list"></i>Servicios, Tecnologías y Medicamentos
            {/* «N servicios y M medicamentos sin tarifa» (vigentes con valor unitario 0) */}
            <ContadorSinTarifa servicios={cntSvc?.sinTarifa || 0} medicamentos={cntMed?.sinTarifa || 0} />
          </div>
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
              {/* key={recarga}: tras «Guardar» o «Actualizar datos» la tabla vuelve a leer de la BD.
                  Eliminar marca la fila (pendiente); «Guardar» la borra. */}
              <TablaServiciosNT key={`svc-${recarga}`} idNt={nt.id} editable={ntEditable} onResumen={onResumenEd}
                                enConcertacion={enConcertacion}
                                periodo={enConcertacion ? mesesCalc : undefined} onTotalServicios={onTotalServiciosEd}
                                eliminados={pend.svc} onEliminar={i => marcar('svc', i, true)}
                                onRestaurar={i => marcar('svc', i, false)}
                                restaurar={pend.svcRest} onRestaurarExcluido={(i, si) => marcar('svcRest', i, si)} />
            </div>
            <div style={{ display: tab === 'med' ? 'block' : 'none' }}>
              {/* Medicamentos: valores de solo lectura en todos los módulos (población de la base, costo del catálogo) */}
              {/* Proyección: agregar / eliminar / recalcular · Concertación: solo excluir / restaurar (locales a Concertación) */}
              <TablaMedicamentosNT key={`med-${recarga}`} idNt={nt.id} editable={ntEditable}
                                   enConcertacion={enConcertacion} periodo={enConcertacion ? mesesCalc : undefined}
                                   onResumen={onResumenEd} onTotalMedicamentos={onTotalMedicamentosEd}
                                   eliminados={pend.med}
                                   onEliminar={i => marcar('med', i, true)} onRestaurar={i => marcar('med', i, false)}
                                   restaurar={pend.medRest} onRestaurarExcluido={(i, si) => marcar('medRest', i, si)} />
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
          <div className="nt-sh"><i className="fas fa-table-list"></i>Servicios, Tecnologías y Medicamentos
            {/* La NT nueva nace sin tarifas: todos los ítems van en 0 */}
            <ContadorSinTarifa servicios={svcRows.filter(s => sinTarifa(s.tarifa)).length}
                               medicamentos={medRows.filter(m => sinTarifa(m.costo_unitario)).length} />
          </div>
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
            {/* TAB SERVICIOS: MISMA tabla que Editar NT y Concertación (componente compartido).
                Todo es solo lectura: Población (calculada) y Valor unitario (0 = «Sin tarifa»: se asigna
                con Actualizar tarifas). El Valor total se calcula con esa misma tarifa (svcCalc). */}
            {tab === 'svc' && (
              <TablaServicios filas={svcFilas} calc={svcCalc} periodo={periodo} />
            )}

            {/* TAB MEDICAMENTOS */}
            {tab === 'med' && (<>
              <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
                <input type="text" className="form-control form-control-sm" placeholder="🔍 CUM, ATC, principio activo…"
                       style={{ maxWidth: 280 }} value={fMed} onChange={e => setFMed(e.target.value)} />
                <button className="btn btn-xs btn-outline-secondary" onClick={() => setFMed('')}>Limpiar</button>
                {/* Total de filas mostradas (con la búsqueda aplicada) */}
                <TotalFilas total={medVis.length} />
              </div>
              <AvisosMedicamentos avisos={avisosMed} />
              {/* Alto FIJO (tabla-scroll, el mismo en todas las tablas): mismo alto que la pestaña de servicios */}
              <div className="tbl-scroll tabla-scroll">
                <table className="table table-bordered s-tbl" style={{ minWidth: ANCHO_TABLA_MEDICAMENTOS }}>
                  <thead><tr><EncabezadosMedicamentos /></tr></thead>
                  <tbody>
                    {medVis.map(m => {
                      const c = medCalc[m._i] || {};
                      return (<tr key={m.id}>
                        {/* Las 14 columnas de la plantilla (mismas celdas que Editar NT y Concertación), de
                            solo lectura: población de la Base de Medicamentos y costo unitario del catálogo */}
                        <CeldasMedicamento m={{ ...m, poblacion: m.pob }} c={c} />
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
          Solo se muestra si hay alguna ACCIÓN (guardar / enviar): Nueva NT, Editar NT (Proyección) y
          Concertación editable. En «Ver NT» se oculta: «Volver» de arriba sale y el valor está en
          «TOTAL NT» del panel Resumen NT. */}
      {(!esEdicion
        || enConcertacion
        || modo === 'editar') && (
      <div className="sbar">
        <div className="text-dark small">
          <i className="fas fa-calculator me-1"></i>Valor NT{enConcertacion ? ` (${mesesCalc} ${mesesCalc === 1 ? 'mes' : 'meses'})` : ''}:{' '}
          <strong className="text-danger">{cop(totalView)}</strong>
        </div>
        <div className="ms-auto d-flex gap-2">
          {/* «Cancelar» solo en Nueva NT (sale al listado; «Volver» regresa a elegir prestador).
              En Editar NT y Concertación se quitó: repetía «Volver», que es la forma de salir sin guardar. */}
          {!esEdicion && (
            <button className="btn btn-sm btn-outline-secondary" onClick={() => navigate(rutaVolver)}>
              <i className="fas fa-xmark me-1"></i>Cancelar
            </button>)}
          {/* Contrataciones: guardar los ajustes de la NT (solo mientras está pendiente, sin contrato) */}
          {/* Sin estilo en línea: el radio y el color #5F9EA0 vienen del tema (sontec.css) */}
          {/* Concertación: [ Calcular ] [ Guardar ajustes ] — Calcular simula el valor para el
              Período (m) sin guardar (también en una NT ya Concertada); Guardar ajustes lo persiste */}
          {enConcertacion && (
            <button type="button" className="btn btn-sm btn-warning fw-bold"
                    onClick={onCalcular}
                    title={`Calcular el valor para ${periodo} mes(es) (sin los ${nExcluidos} excluido(s))`
                      + (periodoSinCalcular ? ` · los valores mostrados son de ${mesesCalc} mes(es)` : '')}>
              <i className="fas fa-calculator me-1"></i>Calcular
              {/* Aviso: el período del select aún no está calculado */}
              {periodoSinCalcular && <span className="badge bg-danger ms-2">{periodo} m</span>}
            </button>)}
          {enConcertacion && ntEditable && (
            <button className="btn btn-sm btn-success fw-bold"
                    onClick={() => onGuardarAjustes()} disabled={proc}
                    title="Guardar período, fase y exclusiones de la NT (solo en Concertación)">
              {proc ? <><span className="spinner-border spinner-border-sm me-1"></span>Guardando…</>
                    : <><i className="fas fa-floppy-disk me-1"></i>Guardar ajustes</>}
              {hayPendientes && !proc && <span className="badge bg-danger ms-2" title="Cambios pendientes">{nPendientes}</span>}
            </button>
          )}
          {esEdicion ? (
            // Editar NT (① Proyección): solo [ Guardar ] («Volver», arriba, sale sin guardar).
            // «Enviar a concertación» ya NO está aquí: se hace desde el listado de Notas Técnicas RCV.
            // En otro estado la vista es solo lectura (modo 'ver') y no se muestra.
            modo === 'editar' && (<>
              {/* Guardar: persiste los ajustes pendientes (eliminaciones y cambios) y recalcula costos */}
              <button className="btn btn-warning flex-fill fw-bold" onClick={() => onGuardarNT()} disabled={proc}
                      title={hayPendientes ? 'Guardar los cambios pendientes de la NT' : 'Guardar la NT (recalcula los costos)'}>
                {proc ? <><span className="spinner-border spinner-border-sm me-1"></span>Guardando…</>
                      : <><i className="fas fa-floppy-disk me-1"></i>Guardar</>}
                {hayPendientes && !proc && (
                  <span className="badge bg-danger ms-2" title="Cambios pendientes">
                    {nPendientes}</span>)}
              </button>
            </>)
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
