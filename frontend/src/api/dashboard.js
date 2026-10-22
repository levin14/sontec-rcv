import api from './client';
// Resumen de indicadores del dashboard.
export const getDashboard = () => api.get('/dashboard').then(r => r.data);
