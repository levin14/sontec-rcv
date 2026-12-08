import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import api from '../api/client';
import { registrarActividad, guardarMotivoCierre } from '../utils/sesion';

// Pantallas EPS en orden de menú, con el módulo de permisos que las habilita.
// Se usa para mostrar el menú y para elegir la pantalla de inicio de cada usuario.
// (Descargar plantilla y Fijar período NT no son pantallas: son ventanas modales del menú.)
export const PANTALLAS = [
  { ruta: '/dashboard',         modulo: 'dashboard' },
  { ruta: '/notas',             modulo: 'nt_cv' },
  { ruta: '/concertacion',      modulo: 'concertacion' },
  { ruta: '/evaluacion',        modulo: 'evaluacion_nt' },     // Evaluación NT (realizar la evaluación)
  { ruta: '/evaluacion/evaluadas', modulo: 'nt_evaluadas' },   // NT Evaluadas (consulta)
  { ruta: '/seguimiento',       modulo: 'seguimiento_nt' },    // Seguimiento NT
  { ruta: '/consulta',          modulo: 'consulta_poblacion' },
  { ruta: '/consulta/graficas', modulo: 'graficas_poblacion' },
  { ruta: '/admin/usuarios',    modulo: 'admin_usuarios' },
  { ruta: '/admin/prestadores', modulo: 'admin_prestadores' },
  { ruta: '/tecnologias',       modulo: 'modificar_tecnologias' },   // en Administración, debajo de Prestadores
  { ruta: '/admin/bases',       modulo: 'admin_bases' },
  { ruta: '/admin/plantillas',  modulo: 'control_plantillas' },    // debajo de Fijar período NT (modal)
];

// Contexto de autenticación: usuario + token + permisos, con login/logout.
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [usuario, setUsuario] = useState(null);
  const [cargando, setCargando] = useState(true);

  // Trae el usuario y sus permisos ACTUALES desde el backend.
  // sinActividad: es una petición automática (al cargar o al volver a la pestaña), no del usuario,
  // así que NO reinicia el contador de inactividad.
  // Solo se aplica si el token sigue guardado: si mientras tanto la sesión se cerró (p. ej. por
  // inactividad al volver a la pestaña), la respuesta no la «revive».
  const refrescar = useCallback(() => api.get('/auth/me', { sinActividad: true })
    .then((r) => { if (r.data.success && localStorage.getItem('sontec_token')) setUsuario(r.data.data); })
    .catch((e) => {
      if (e.response?.status === 401) { localStorage.removeItem('sontec_token'); setUsuario(null); }
    }), []);

  // Al montar: si hay token, valida contra /auth/me y restaura sesión.
  useEffect(() => {
    const token = localStorage.getItem('sontec_token');
    if (!token) { setCargando(false); return; }
    refrescar().finally(() => setCargando(false));
  }, [refrescar]);

  // Al volver a la pestaña se refrescan los permisos (por si un administrador los cambió)
  useEffect(() => {
    const alVolver = () => { if (document.visibilityState === 'visible' && localStorage.getItem('sontec_token')) refrescar(); };
    document.addEventListener('visibilitychange', alVolver);
    return () => document.removeEventListener('visibilitychange', alVolver);
  }, [refrescar]);

  async function login(nombre_usuario, password) {
    const r = await api.post('/auth/login', { nombre_usuario, password });
    if (!r.data.success) throw new Error(r.data.message || 'Error de autenticación');
    const { usuario, token, destino } = r.data.data;
    localStorage.setItem('sontec_token', token);
    localStorage.setItem('sontec_user', JSON.stringify(usuario));
    guardarMotivoCierre(null);
    registrarActividad(true);        // el contador de inactividad arranca desde el ingreso
    setUsuario(usuario);
    return destino;
  }

  // Cierra la sesión local. motivo ('inactividad', 'expirada'…) queda guardado para que las
  // demás pestañas abiertas también se cierren y muestren el mismo mensaje.
  function logout(motivo = null) {
    guardarMotivoCierre(motivo);
    localStorage.removeItem('sontec_token');
    localStorage.removeItem('sontec_user');
    setUsuario(null);
  }

  // ¿El usuario puede <accion> en <modulo>? (modulo puede ser una lista: basta con uno)
  const puede = useCallback((modulo, accion = 'ver') => {
    const lista = Array.isArray(modulo) ? modulo : [modulo];
    return lista.some(m => !!usuario?.permisos?.[m]?.[accion]);
  }, [usuario]);

  // Primera pantalla a la que el usuario tiene acceso (su pantalla de inicio)
  const inicio = useCallback(() => {
    if (!usuario) return '/login';
    if (usuario.tipo_usuario === 'IPS') return puede('evaluacion') ? '/prestador' : null;
    return PANTALLAS.find(p => puede(p.modulo))?.ruta || null;
  }, [usuario, puede]);

  return (
    <AuthContext.Provider value={{ usuario, cargando, login, logout, puede, inicio, refrescar }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
