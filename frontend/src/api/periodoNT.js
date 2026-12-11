import api from './client';
// «Fijar período NT»: año con el que se genera el Código NT (NT-RCCVM-{año}{consecutivo})
export const obtenerPeriodoNT = () => api.get('/periodo-nt').then(r => r.data);
export const fijarPeriodoNT = (anio) => api.put('/periodo-nt', { anio }).then(r => r.data);
