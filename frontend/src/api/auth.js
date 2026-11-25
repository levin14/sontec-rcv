import api from './client';

// Cambio de contraseña del usuario en sesión (exige la contraseña actual)
export const cambiarPassword = (actual, nueva) =>
  api.post('/auth/cambiar-password', { actual, nueva }).then(r => r.data);
