import api from './client';
// Submódulo «NT Evaluadas»: consulta (solo lectura) de las NT ya evaluadas (permiso nt_evaluadas)

// params: { anio, depto, mun, q, resultado: 'verde'|'amarillo'|'rojo' }
// → data: { notas: [...], resultados: { verde: 'Cumple', … }, umbrales }
export const listarNtEvaluadas = (params = {}) => api.get('/nt-evaluadas/notas', { params }).then(r => r.data);

// Detalle de una evaluación (solo lectura), diagnóstico de una actividad y Excel
export const obtenerEvaluacionConsulta = (id) => api.get(`/nt-evaluadas/evaluaciones/${id}`).then(r => r.data);
export const diagnosticarActividadConsulta = (id, idDetalle, mes) =>
  api.get(`/nt-evaluadas/evaluaciones/${id}/diagnostico`, { params: { id_detalle: idDetalle, mes } }).then(r => r.data);
export const descargarExcelConsulta = (id) =>
  api.get(`/nt-evaluadas/evaluaciones/${id}/excel`, { responseType: 'blob' });
