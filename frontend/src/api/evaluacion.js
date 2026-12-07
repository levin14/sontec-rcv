import api from './client';
// Módulo «Evaluación de Nota Técnica» (programado de la NT vs ejecutado según RIPS)

// NT contratadas que se pueden evaluar, con el resumen de sus evaluaciones.
// params opcional: { anio } (año del código NT; sin anio = todos los años)
export const listarNotasEvaluar = (params = {}) => api.get('/evaluacion-nt/notas', { params }).then(r => r.data);

// Carga el Excel de RIPS y calcula (crea o recalcula el BORRADOR del periodo)
// datos: { id_nt, anio, trimestre, meses: ['ABRIL', …], desde, hasta, archivo: File }
export const calcularEvaluacion = (datos) => {
  const fd = new FormData();
  fd.append('id_nt', datos.id_nt); fd.append('anio', datos.anio); fd.append('trimestre', datos.trimestre);
  fd.append('meses', datos.meses.join(','));
  if (datos.desde) fd.append('desde', datos.desde);
  if (datos.hasta) fd.append('hasta', datos.hasta);
  fd.append('archivo', datos.archivo);
  return api.post('/evaluacion-nt/calcular', fd, { headers: { 'Content-Type': 'multipart/form-data' } }).then(r => r.data);
};

// Ciclo de vida ③: «En evaluación» → «Evaluada» (requiere evaluaciones cerradas, sin borradores)
export const finalizarEvaluacionNT = (idNt) => api.post(`/evaluacion-nt/notas/${idNt}/finalizar`).then(r => r.data);

export const obtenerEvaluacion = (id) => api.get(`/evaluacion-nt/${id}`).then(r => r.data);
// { observaciones, observaciones_actividad: { id_detalle: texto } }
export const guardarEvaluacion = (id, datos) => api.put(`/evaluacion-nt/${id}`, datos).then(r => r.data);
export const cerrarEvaluacion = (id) => api.post(`/evaluacion-nt/${id}/cerrar`).then(r => r.data);
export const diagnosticarActividad = (id, idDetalle, mes) =>
  api.get(`/evaluacion-nt/${id}/diagnostico`, { params: { id_detalle: idDetalle, mes } }).then(r => r.data);
export const descargarExcelEvaluacion = (id) =>
  api.get(`/evaluacion-nt/${id}/excel`, { responseType: 'blob' });
