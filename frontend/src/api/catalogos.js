import api from './client';
import { procesarNDJSON } from './streaming';

// Servicios
export const listarServicios = (params) => api.get('/catalogos/servicios', { params }).then(r => r.data);
export const crearServicio   = (d)      => api.post('/catalogos/servicios', d).then(r => r.data);
export const editarServicio  = (id, d)  => api.put(`/catalogos/servicios/${id}`, d).then(r => r.data);
// Registros que comparten el CUPS del servicio (confirmación antes de guardar en grupo)
export const resumenMismoCups = (id)    => api.get(`/catalogos/servicios/${id}/mismo-cups`).then(r => r.data);
// Medicamentos
export const listarMedicamentos = (params) => api.get('/catalogos/medicamentos', { params }).then(r => r.data);
export const crearMedicamento   = (d)       => api.post('/catalogos/medicamentos', d).then(r => r.data);
export const editarMedicamento  = (id, d)   => api.put(`/catalogos/medicamentos/${id}`, d).then(r => r.data);
// Eliminar (tipo: 'svc' | 'med')
export const eliminarCatalogo   = (tipo, id) => api.delete(`/catalogos/${tipo}/${id}`).then(r => r.data);

// «Actualizar tarifas» (VALOR UNITARIO por CUPS / COSTO UNITARIO por CUMS de las NT ya generadas)
// tipo: 'cups' | 'cums'
export const descargarPlantillaTarifas = (tipo) =>
  api.get('/catalogos/tarifas/plantilla', { params: { tipo }, responseType: 'blob' });
// modo: 'validar' (solo resumen, no guarda) | 'aplicar'. Streaming NDJSON con el avance (como la Carga de Bases)
// anio: vigencia de las NT (filtra las NT) · anioTarifa: año de las tarifas (solo referencia, se guarda en la carga)
export function procesarTarifas(tipo, anio, anioTarifa, modo, file, callbacks = {}) {
  const fd = new FormData();
  fd.append('tipo', tipo); fd.append('anio', anio); fd.append('anio_tarifa', anioTarifa);
  fd.append('modo', modo); fd.append('archivo', file);
  return procesarNDJSON('/catalogos/tarifas/procesar', fd, callbacks);
}
// «Descargar resultado (Excel)»: el resultado que muestra la pantalla, una hoja por sección
export const descargarResultadoTarifas = (resultado) =>
  api.post('/catalogos/tarifas/resultado-excel', resultado, { responseType: 'blob' });
