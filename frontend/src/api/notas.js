import api from './client';

// ── Listado y detalle ──
export const listarNotas  = (params) => api.get('/notas', { params }).then(r => r.data);
export const detalleNota   = (id)     => api.get(`/notas/${id}`).then(r => r.data);
// Tabla de prestadores con el conteo de NT creadas (nuevo flujo de creación)
export const prestadoresConNT = ()      => api.get('/notas/prestadores').then(r => r.data);
// NT de un prestador: sin año → vigentes; con año → histórico de ese año
export const notasDePrestador = (id, anio) =>
  api.get(`/notas/prestadores/${id}/notas`, { params: anio ? { anio } : {} }).then(r => r.data);
export const previewNota   = (payload)=> api.post('/notas/preview', payload).then(r => r.data);
// Versión de la NT: tipo='enviada' (snapshot) | 'contratada' (estado vivo con ajustes)
export const versionNota   = (id, tipo) => api.get(`/notas/${id}/version`, { params: { tipo } }).then(r => r.data);
// Descarga (blob) del Excel de población (susceptible + objeto) de la NT
export const descargarPoblacionExcel = (id) =>
  api.get(`/notas/${id}/poblacion-excel`, { responseType: 'blob' });
export const generarNota   = (payload)=> api.post('/notas/generar', payload).then(r => r.data);
export const actualizarNota= (id, confirmar) =>
  api.post(`/notas/${id}/actualizar`, { confirmar }).then(r => r.data);
export const prestadorPorCod = (cod) => api.get(`/notas/prestador/${cod}`).then(r => r.data);

// ── Población (modal de filtros) ──
export const getDepartamentos = ()       => api.get('/poblacion/departamentos').then(r => r.data);
export const getMunicipios    = (d)      => api.get('/poblacion/municipios', { params: { departamento: d } }).then(r => r.data);
export const getPrestadores   = (d, m)   => api.get('/poblacion/prestadores', { params: { departamento: d, municipio: m } }).then(r => r.data);
export const getCargas        = (cod)    => api.get('/poblacion/cargas', { params: { cod } }).then(r => r.data);
export const getConteos       = (f)      => api.get('/poblacion/conteos', { params: f }).then(r => r.data);

// ── Fase 3: Concertación y flujo de estados ──
export const enviarConcertacion = (id) => api.post(`/notas/${id}/enviar-concertacion`).then(r => r.data);
export const concertar          = (id) => api.post(`/notas/${id}/concertar`).then(r => r.data);
export const guardarContrato    = (id, numero_contrato) =>
  api.post(`/notas/${id}/contrato`, { numero_contrato }).then(r => r.data);
export const enviarIps          = (id) => api.post(`/notas/${id}/enviar-ips`).then(r => r.data);
// Bandeja de concertación con filtros (estado: pendientes|devueltas|aprobadas, desde, hasta)
export const listarConcertacion = (params) => api.get('/concertacion', { params }).then(r => r.data);
// Devolver NT a Notas Técnicas con observaciones
export const devolverNota       = (id, observaciones) =>
  api.post(`/notas/${id}/devolver`, { observaciones }).then(r => r.data);
// Asignar contrato / aprobar NT (marca userAsignado)
export const asignarContrato    = (id, numero_contrato) =>
  api.post(`/notas/${id}/asignar-contrato`, { numero_contrato }).then(r => r.data);
export const listarIps          = ()   => api.get('/prestador/notas').then(r => r.data);

// ── Consulta Población (módulo consultaUsuario) ──
export const consultarPoblacion = (params) => api.get('/poblacion/consulta', { params }).then(r => r.data);

// ── Ítems de la NT: Servicios y Tecnologías ──
export const listarServiciosNT = (id)            => api.get(`/notas/${id}/servicios`).then(r => r.data);
export const agregarServicioNT = (id, payload)   => api.post(`/notas/${id}/servicios`, payload).then(r => r.data);
export const editarServicioNT  = (id, it, p)     => api.put(`/notas/${id}/servicios/${it}`, p).then(r => r.data);
export const eliminarServicioNT= (id, it)        => api.delete(`/notas/${id}/servicios/${it}`).then(r => r.data);

// ── Ítems de la NT: Medicamentos ──
export const listarMedicamentosNT = (id)          => api.get(`/notas/${id}/medicamentos`).then(r => r.data);
export const agregarMedicamentoNT = (id, payload) => api.post(`/notas/${id}/medicamentos`, payload).then(r => r.data);
export const editarMedicamentoNT  = (id, it, p)   => api.put(`/notas/${id}/medicamentos/${it}`, p).then(r => r.data);
export const eliminarMedicamentoNT= (id, it)      => api.delete(`/notas/${id}/medicamentos/${it}`).then(r => r.data);

// ── Ítems de la NT: Bases de población ──
export const poblacionSusceptibleNT = (id, params) => api.get(`/notas/${id}/poblacion-susceptible`, { params }).then(r => r.data);
export const poblacionObjetoNT      = (id, params) => api.get(`/notas/${id}/poblacion-objeto`, { params }).then(r => r.data);

// ── Catálogos para los modales (listas desplegables) ──
export const catalogoServicios    = (params) => api.get('/catalogos/servicios', { params }).then(r => r.data);
export const catalogoMedicamentos = (params) => api.get('/catalogos/medicamentos', { params }).then(r => r.data);
