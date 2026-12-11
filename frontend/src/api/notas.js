import api from './client';

// ── Listado y detalle ──
export const listarNotas  = (params) => api.get('/notas', { params }).then(r => r.data);
export const detalleNota   = (id)     => api.get(`/notas/${id}`).then(r => r.data);
// Tabla de prestadores con el conteo de NT creadas (nuevo flujo de creación)
export const prestadoresConNT = ()      => api.get('/notas/prestadores').then(r => r.data);
// NT de un prestador: sin año → vigentes; con año → histórico de ese año
export const notasDePrestador = (id, anio) =>
  api.get(`/notas/prestadores/${id}/notas`, { params: anio ? { anio } : {} }).then(r => r.data);
// Plantillas Excel de NT: listado (nombre + fecha de última modificación) y descarga
export const listarPlantillasNT = () => api.get('/notas/plantillas').then(r => r.data);
export const descargarPlantillaNT = (nombre) =>
  api.get(`/notas/plantillas/${encodeURIComponent(nombre)}`, { responseType: 'blob' });
export const previewNota   = (payload)=> api.post('/notas/preview', payload).then(r => r.data);
// Descarga (blob) del Excel de población (susceptible + objeto) de la NT
export const descargarPoblacionExcel = (id) =>
  api.get(`/notas/${id}/poblacion-excel`, { responseType: 'blob' });
export const generarNota   = (payload)=> api.post('/notas/generar', payload).then(r => r.data);
export const actualizarNota= (id, confirmar) =>
  api.post(`/notas/${id}/actualizar`, { confirmar }).then(r => r.data);
export const prestadorPorCod = (cod) => api.get(`/notas/prestador/${cod}`).then(r => r.data);

// ── Población (modal de filtros) ──
// (Departamentos y municipios ya no salen de la población: catálogo único → hooks/useGeo)
export const getPrestadores   = (d, m)   => api.get('/poblacion/prestadores', { params: { departamento: d, municipio: m } }).then(r => r.data);
// Agregados de la población susceptible para el módulo Gráficas de población
export const getGraficasPoblacion = (params) => api.get('/poblacion/graficas', { params }).then(r => r.data);
// Drill-down geográfico: sin depto → por departamento; con depto → por municipio de ese departamento
export const getGraficasGeo = (params) => api.get('/poblacion/graficas/geo', { params }).then(r => r.data);
export const getCargas        = (cod)    => api.get('/poblacion/cargas', { params: { cod } }).then(r => r.data);
export const getConteos       = (f)      => api.get('/poblacion/conteos', { params: f }).then(r => r.data);

// ── Fase 3: Concertación y flujo de estados ──
// Detalle de la NT para el modal de confirmación del envío (incluye si el ciclo lo permite)
export const resumenEnvioNT = (id) => api.get(`/notas/${id}/resumen-envio`).then(r => r.data);
export const enviarConcertacion = (id) => api.post(`/notas/${id}/enviar-concertacion`).then(r => r.data);
// (Se eliminaron concertar() y enviarIps(): la NT queda «Concertada» solo al asignar el contrato
//  y de ahí pasa a Evaluación NT.)
export const guardarContrato    = (id, numero_contrato) =>
  api.post(`/notas/${id}/contrato`, { numero_contrato }).then(r => r.data);
// Bandeja de concertación con filtros (estado: valor real de la NT, codigo, anio, depto, mun)
export const listarConcertacion = (params) => api.get('/concertacion', { params }).then(r => r.data);
// Devolver NT a Notas Técnicas con observaciones
export const devolverNota       = (id, observaciones) =>
  api.post(`/notas/${id}/devolver`, { observaciones }).then(r => r.data);
// Ciclo de vida ② → ③: la NT contratada pasa a Evaluación NT (estado EN_EVALUACION)
export const enviarAEvaluacion  = (id) => api.post(`/notas/${id}/enviar-evaluacion`).then(r => r.data);
// Historial de observaciones de devolución de una NT (solo lectura, para Notas Técnicas RCV)
export const getDevoluciones    = (id) => api.get(`/notas/${id}/devoluciones`).then(r => r.data);
// Ajustes de Contrataciones sobre la NT en Concertación: { periodo_meses, fase_atencion }
// Editar NT (Proyección) · «Guardar»: eliminaciones de servicios/medicamentos y cambios de
// medicamentos en UNA transacción; el backend recalcula los costos y audita
export const guardarNT = (id, payload) => api.post(`/notas/${id}/guardar`, payload).then(r => r.data);
export const guardarAjustesConcertacion = (id, ajustes) =>
  api.put(`/notas/${id}/ajustes-concertacion`, ajustes).then(r => r.data);
// Asignar contrato / aprobar NT (marca userAsignado)
// fecha_inicio / fecha_fin: vigencia del contrato (AAAA-MM-DD)
export const asignarContrato    = (id, numero_contrato, fecha_inicio, fecha_fin) =>
  api.post(`/notas/${id}/asignar-contrato`, { numero_contrato, fecha_inicio, fecha_fin }).then(r => r.data);
export const listarIps          = ()   => api.get('/prestador/notas').then(r => r.data);

// ── Consulta Población (módulo consultaUsuario) ──
export const consultarPoblacion = (params) => api.get('/poblacion/consulta', { params }).then(r => r.data);

// ── Ítems de la NT: Servicios y Tecnologías ──
export const listarServiciosNT = (id)            => api.get(`/notas/${id}/servicios`).then(r => r.data);
export const agregarServicioNT = (id, payload)   => api.post(`/notas/${id}/servicios`, payload).then(r => r.data);
// Pob.Esp. calculada con la población de la NT + tarifa del catálogo + si ya está en la NT
export const poblacionServicioNT = (id, idCat)   => api.get(`/notas/${id}/poblacion-servicio`, { params: { id_catalogo: idCat } }).then(r => r.data);
export const eliminarServicioNT= (id, it)        => api.delete(`/notas/${id}/servicios/${it}`).then(r => r.data);
// Concertación: asigna una tarifa a TODAS las filas de la NT con ese código CUPS
export const asignarTarifaCups = (id, codigo_cups, tarifa) =>
  api.put(`/notas/${id}/tarifa-cups`, { codigo_cups, tarifa }).then(r => r.data);
// Editar NT (solo ① Proyección): VALOR UNITARIO de los servicios = tarifa actual del catálogo
export const actualizarTarifasCatalogoNT = (id) =>
  api.post(`/notas/${id}/servicios/actualizar-tarifas`).then(r => r.data);

// ── Ítems de la NT: Medicamentos ──
export const listarMedicamentosNT = (id)          => api.get(`/notas/${id}/medicamentos`).then(r => r.data);
export const agregarMedicamentoNT = (id, payload) => api.post(`/notas/${id}/medicamentos`, payload).then(r => r.data);
// (Se quitó editarMedicamentoNT: población y costo unitario de medicamentos no se editan a mano)
export const eliminarMedicamentoNT= (id, it)      => api.delete(`/notas/${id}/medicamentos/${it}`).then(r => r.data);
// Población (Base de Medicamentos) y costo unitario (catálogo) de medicamentos (Editar NT, solo ① Proyección)
export const recalcularPoblacionMedicamentosNT = (id) =>
  api.post(`/notas/${id}/medicamentos/recalcular-poblacion`).then(r => r.data);

// ── Ítems de la NT: Bases de población ──
export const poblacionSusceptibleNT = (id, params) => api.get(`/notas/${id}/poblacion-susceptible`, { params }).then(r => r.data);
export const poblacionObjetoNT      = (id, params) => api.get(`/notas/${id}/poblacion-objeto`, { params }).then(r => r.data);

// ── Catálogos para los modales (listas desplegables) ──
export const catalogoServicios    = (params) => api.get('/catalogos/servicios', { params }).then(r => r.data);
export const catalogoMedicamentos = (params) => api.get('/catalogos/medicamentos', { params }).then(r => r.data);
