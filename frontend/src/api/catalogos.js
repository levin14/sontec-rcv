import api from './client';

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
