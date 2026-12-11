import api from './client';
import { procesarNDJSON } from './streaming';
// Usuarios
// params: { q, id_rol, tipo, activo }
export const listarUsuarios = (params) => api.get('/admin/usuarios', { params }).then(r => r.data);
export const crearUsuario   = (d)      => api.post('/admin/usuarios', d).then(r => r.data);
export const editarUsuario  = (id, d)  => api.put(`/admin/usuarios/${id}`, d).then(r => r.data);
// Roles / permisos
export const listarRoles    = ()       => api.get('/admin/roles').then(r => r.data);
export const crearRol       = (d)      => api.post('/admin/roles', d).then(r => r.data);
export const editarRol      = (id, d)  => api.put(`/admin/roles/${id}`, d).then(r => r.data);
export const permisosRol    = (id)     => api.get(`/admin/roles/${id}/permisos`).then(r => r.data);
export const guardarPermisos= (id, permisos) => api.put(`/admin/roles/${id}/permisos`, { permisos }).then(r => r.data);
// Prestadores
// q: búsqueda (razón social, código o NIT); depto / mun: filtros opcionales por ubicación del prestador
export const listarPrestadores = (q, depto, mun) =>
  api.get('/admin/prestadores', { params: { q, depto: depto || undefined, mun: mun || undefined } }).then(r => r.data);
export const crearPrestador    = (d)     => api.post('/admin/prestadores', d).then(r => r.data);
export const editarPrestador   = (id, d) => api.put(`/admin/prestadores/${id}`, d).then(r => r.data);
// Control plantillas: plantillas Excel de Nota Técnica (plantillas_nt)
export const listarPlantillasNT  = ()   => api.get('/admin/plantillas-nt').then(r => r.data);
// Activas: para el select PLANTILLA de Prestadores
export const plantillasNTActivas = ()   => api.get('/admin/plantillas-nt/activas').then(r => r.data);
export const cargarPlantillaNT   = (nombre, descripcion, file) => {
  const fd = new FormData(); fd.append('nombre', nombre); fd.append('descripcion', descripcion || ''); fd.append('archivo', file);
  return api.post('/admin/plantillas-nt', fd, { headers: { 'Content-Type': 'multipart/form-data' } }).then(r => r.data);
};
export const descargarArchivoPlantillaNT = (id) => api.get(`/admin/plantillas-nt/${id}/archivo`, { responseType: 'blob' });
export const predeterminadaPlantillaNT   = (id) => api.put(`/admin/plantillas-nt/${id}/predeterminada`).then(r => r.data);
export const estadoPlantillaNT   = (id, activa) => api.put(`/admin/plantillas-nt/${id}/estado`, { activa }).then(r => r.data);
export const eliminarPlantillaNT = (id) => api.delete(`/admin/plantillas-nt/${id}`).then(r => r.data);
// Geo (departamento -> municipios dependientes)
export const geoDepartamentos = ()  => api.get('/admin/geo/departamentos').then(r => r.data);
export const geoMunicipios    = (d) => api.get('/admin/geo/municipios', { params: { departamento: d } }).then(r => r.data);

// Cargas
export const listarCargas = ()          => api.get('/admin/cargas').then(r => r.data);
export const descargarPlantilla = (tipo) =>
  api.get('/admin/cargas/plantilla', { params: { tipo }, responseType: 'blob' });
// Excel con los usuarios del archivo de población objeto que ya están en la Población Susceptible
export const descargarListadoSusceptible = (usuarios) =>
  api.post('/admin/cargas/listado-susceptible', usuarios, { responseType: 'blob' });
// Encabezados de la plantilla (sincronizados con el backend, sin id/id_carga)
export const plantillaColumnas = (tipo) =>
  api.get('/admin/cargas/plantilla-columnas', { params: { tipo } }).then(r => r.data);
// (validarCarga se quitó: la pantalla ya no tiene «Validar estructura»; el endpoint /cargas/validar sigue en el backend)
export const subirCarga   = (tipo, file) => {
  const fd = new FormData(); fd.append('tipo', tipo); fd.append('archivo', file);
  return api.post('/admin/cargas', fd, { headers: { 'Content-Type': 'multipart/form-data' } }).then(r => r.data);
};

/**
 * Carga en 3 pasos INFORMANDO EL AVANCE (POST /admin/cargas/procesar).
 * El backend responde en streaming NDJSON: una línea { success, data, message, code } por evento.
 *   onSubida(porcentaje)  → avance de la SUBIDA del archivo (0–100).
 *   onAvance(data)        → cada evento { tipo:'progreso', paso, etapa, porcentaje, mensaje }.
 * Devuelve (Promise) la respuesta estándar FINAL: la del resultado ({ data: { tipo:'resultado', … } })
 * o la de error (p. ej. 403/422 antes de empezar, o 500 si algo falló durante la carga).
 * El envío y la lectura del NDJSON son los de api/streaming.js (compartidos con «Actualizar tarifas»).
 */
export function procesarCarga(tipo, file, callbacks = {}) {
  const fd = new FormData(); fd.append('tipo', tipo); fd.append('archivo', file);
  return procesarNDJSON('/admin/cargas/procesar', fd, callbacks);
}
