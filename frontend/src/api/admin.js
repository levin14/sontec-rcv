import api from './client';
import { registrarActividad, avisarSesionExpirada, guardarMotivoCierre } from '../utils/sesion';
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
 * Se usa XMLHttpRequest (y no fetch) porque informa también el avance de la subida.
 */
export function procesarCarga(tipo, file, { onSubida, onAvance } = {}) {
  return new Promise((resolve, reject) => {
    const fd = new FormData(); fd.append('tipo', tipo); fd.append('archivo', file);
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${api.defaults.baseURL}/admin/cargas/procesar`);
    const token = localStorage.getItem('sontec_token');
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    registrarActividad();                     // iniciar la carga es actividad del usuario

    let leido = 0;          // caracteres de la respuesta ya procesados
    let final = null;       // última respuesta que no es de avance (resultado o error)
    // Procesa las líneas COMPLETAS que hayan llegado (la última puede venir a medias)
    const procesarLineas = (hastaElFinal = false) => {
      const texto = xhr.responseText || '';
      const fin = hastaElFinal ? texto.length : texto.lastIndexOf('\n') + 1;
      if (fin <= leido) return;
      texto.slice(leido, fin).split('\n').forEach(linea => {
        if (!linea.trim()) return;
        try {
          const j = JSON.parse(linea);
          if (j?.data?.tipo === 'progreso') onAvance?.(j.data);
          else final = j;
        } catch { /* línea incompleta o no JSON: se ignora */ }
      });
      leido = fin;
    };

    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onSubida?.(Math.round((e.loaded / e.total) * 100)); };
    xhr.upload.onload = () => onSubida?.(100);
    xhr.onprogress = () => procesarLineas();
    xhr.onload = () => {
      procesarLineas(true);
      // Errores ANTES de empezar (401/403/422…): el backend responde un JSON estándar normal
      // 401 = token vencido o inválido: se cierra la sesión y se vuelve al login (como en api/client.js)
      if (xhr.status === 401) {
        guardarMotivoCierre('expirada');
        localStorage.removeItem('sontec_token'); localStorage.removeItem('sontec_user');
        avisarSesionExpirada();
      }
      resolve(final || { success: false, data: null, code: xhr.status,
                         message: 'La conexión terminó antes de recibir el resultado de la carga.' });
    };
    xhr.onerror = () => reject(Object.assign(new Error('Network Error'), { code: 'ERR_NETWORK' }));
    xhr.send(fd);
  });
}
