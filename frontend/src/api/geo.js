import api from './client';
// Catálogo ÚNICO de departamentos y municipios (backend/app/data/departamentos_municipios.json).
// Lo sirve nuestro backend (sin consultas a internet). Úselo a través del hook useGeo().
export const getGeo = () => api.get('/catalogos/geo').then(r => r.data);
