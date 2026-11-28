import api from './client';
// Módulo «Seguimiento NT»: línea de tiempo del ciclo de vida de la NT (solo lectura)

// NT del ciclo con su hito actual, % de avance y días transcurridos.
// params opcional: { anio } (año del código NT; sin anio = todos los años)
export const listarSeguimiento = (params = {}) => api.get('/seguimiento-nt/notas', { params }).then(r => r.data);

// Línea de tiempo de una NT: hitos (fecha, usuario, días), días por etapa e historial
export const lineaTiempoNT = (idNt) => api.get(`/seguimiento-nt/notas/${idNt}`).then(r => r.data);
