import api from './client';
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
// Geo (departamento -> municipios dependientes)
export const geoDepartamentos = ()  => api.get('/admin/geo/departamentos').then(r => r.data);
export const geoMunicipios    = (d) => api.get('/admin/geo/municipios', { params: { departamento: d } }).then(r => r.data);

// Cargas
export const listarCargas = ()          => api.get('/admin/cargas').then(r => r.data);
export const descargarPlantilla = (tipo) =>
  api.get('/admin/cargas/plantilla', { params: { tipo }, responseType: 'blob' });
// Encabezados de la plantilla (sincronizados con el backend, sin id/id_carga)
export const plantillaColumnas = (tipo) =>
  api.get('/admin/cargas/plantilla-columnas', { params: { tipo } }).then(r => r.data);
export const validarCarga = (tipo, file) => {
  const fd = new FormData(); fd.append('tipo', tipo); fd.append('archivo', file);
  return api.post('/admin/cargas/validar', fd, { headers: { 'Content-Type': 'multipart/form-data' } }).then(r => r.data);
};
export const subirCarga   = (tipo, file) => {
  const fd = new FormData(); fd.append('tipo', tipo); fd.append('archivo', file);
  return api.post('/admin/cargas', fd, { headers: { 'Content-Type': 'multipart/form-data' } }).then(r => r.data);
};
