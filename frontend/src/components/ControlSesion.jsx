import { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  MS_INACTIVIDAD, MS_AVISO, EVENTO_SESION_EXPIRADA,
  registrarActividad, ultimaActividad, motivoCierreGuardado,
} from '../utils/sesion';

// Eventos que cuentan como actividad del usuario.
// «Fuertes» (clic, tecla, toque): también cierran el aviso previo y reinician el contador.
// «Suaves» (mover el mouse, rueda, scroll): reinician el contador, pero NO cierran el aviso,
// para que un movimiento accidental no lo oculte sin que el usuario lo haya visto.
const EVENTOS_FUERTES = ['mousedown', 'keydown', 'touchstart'];
const EVENTOS_SUAVES = ['mousemove', 'wheel', 'scroll'];

// Texto «m:ss» del tiempo que falta para el cierre
const fmtRestante = (ms) => {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
};

/**
 * Cierre automático de la sesión por INACTIVIDAD (en todos los módulos: se monta una sola vez
 * en App.jsx, dentro del enrutador). Parámetros en utils/sesion.js (MINUTOS_INACTIVIDAD).
 *  - Cualquier actividad (mouse, teclado, clic, scroll, cambio de pantalla o petición a la API)
 *    reinicia el contador.
 *  - SEGUNDOS_AVISO antes del cierre muestra un aviso con cuenta regresiva para continuar.
 *  - Al vencer: borra el token, limpia el estado de autenticación y vuelve al login con el
 *    mensaje «Sesión cerrada por inactividad».
 *  - Si la API rechaza el token (401: vencido o inválido) vuelve al login con su mensaje.
 *  - Si la sesión se cierra en otra pestaña, se cierra también en esta.
 */
export default function ControlSesion() {
  const { usuario, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [restante, setRestante] = useState(null);    // ms para el cierre mientras se muestra el aviso; null = sin aviso
  const enAviso = useRef(false);                     // copia de «hay aviso» para los manejadores de eventos
  const hayUsuario = useRef(false);
  hayUsuario.current = !!usuario;

  const ocultarAviso = useCallback(() => { enAviso.current = false; setRestante(null); }, []);

  // Cierra la sesión y vuelve al login indicando el motivo (lo muestra la pantalla de login)
  const cerrarSesion = useCallback((motivo) => {
    ocultarAviso();
    logout(motivo);
    if (window.location.pathname !== '/login') navigate('/login', { replace: true, state: { motivo } });
  }, [logout, navigate, ocultarAviso]);

  // El usuario elige seguir trabajando: reinicia el contador (en todas las pestañas) y oculta el aviso
  const continuar = useCallback(() => { registrarActividad(true); ocultarAviso(); }, [ocultarAviso]);

  // ── Actividad del usuario: mouse, teclado, clic, toque y scroll ──
  useEffect(() => {
    if (!usuario) return undefined;
    const fuerte = (e) => {
      if (!enAviso.current) { registrarActividad(); return; }
      // Dentro del aviso actúan sus botones (si se cerrara aquí, en el mousedown, el clic en
      // «Cerrar sesión» se perdería); Escape equivale a «Continuar sesión».
      if (e.target?.closest?.('.aviso-sesion .modal-sontec') && e.key !== 'Escape') return;
      continuar();
    };
    const suave = () => { if (!enAviso.current) registrarActividad(); };
    const opc = { capture: true, passive: true };    // capture: también el scroll de tablas y modales internos
    EVENTOS_FUERTES.forEach(ev => window.addEventListener(ev, fuerte, opc));
    EVENTOS_SUAVES.forEach(ev => window.addEventListener(ev, suave, opc));
    return () => {
      EVENTOS_FUERTES.forEach(ev => window.removeEventListener(ev, fuerte, opc));
      EVENTOS_SUAVES.forEach(ev => window.removeEventListener(ev, suave, opc));
    };
  }, [usuario, continuar]);

  // ── Navegación entre pantallas = actividad ──
  // (Recargar la página NO cuenta: si se vuelve tras más de 20 minutos, la sesión se cierra.)
  useEffect(() => {
    if (hayUsuario.current) registrarActividad();
  }, [location.key]);

  // ── Revisión del tiempo inactivo: cada segundo, al volver a la pestaña y al reactivar el equipo ──
  useEffect(() => {
    if (!usuario) { ocultarAviso(); return undefined; }
    const revisar = () => {
      const inactivo = Date.now() - ultimaActividad();
      if (inactivo >= MS_INACTIVIDAD) cerrarSesion('inactividad');
      else if (inactivo >= MS_INACTIVIDAD - MS_AVISO) { enAviso.current = true; setRestante(MS_INACTIVIDAD - inactivo); }
      else if (enAviso.current) ocultarAviso();      // hubo actividad (aquí o en otra pestaña)
    };
    revisar();
    const id = setInterval(revisar, 1000);
    const alVolver = () => { if (document.visibilityState === 'visible') revisar(); };
    document.addEventListener('visibilitychange', alVolver);
    window.addEventListener('focus', revisar);
    return () => {
      clearInterval(id);
      document.removeEventListener('visibilitychange', alVolver);
      window.removeEventListener('focus', revisar);
    };
  }, [usuario, cerrarSesion, ocultarAviso]);

  // ── Token vencido o inválido (la API respondió 401) y cierre desde otra pestaña ──
  useEffect(() => {
    const alExpirar = () => cerrarSesion('expirada');
    const alCambiarStorage = (e) => {
      // Otra pestaña borró el token (cerró sesión, por inactividad o por 401): se cierra aquí también.
      // e.key === null: se limpió todo el localStorage.
      if ((e.key === 'sontec_token' || e.key === null) && !localStorage.getItem('sontec_token') && hayUsuario.current) {
        cerrarSesion(motivoCierreGuardado() || 'otra_pestana');
      }
    };
    window.addEventListener(EVENTO_SESION_EXPIRADA, alExpirar);
    window.addEventListener('storage', alCambiarStorage);
    return () => {
      window.removeEventListener(EVENTO_SESION_EXPIRADA, alExpirar);
      window.removeEventListener('storage', alCambiarStorage);
    };
  }, [cerrarSesion]);

  if (!usuario || restante === null) return null;

  // ── Aviso previo (estilo de los modales SONTEC, por encima de cualquier otra ventana) ──
  return (
    <div className="modal-backdrop-sontec aviso-sesion">
      <div className="modal-sontec" style={{ maxWidth: 460 }} role="alertdialog" aria-modal="true"
           aria-labelledby="aviso-sesion-titulo" aria-describedby="aviso-sesion-texto">
        <div className="modal-sontec-head">
          <strong id="aviso-sesion-titulo"><i className="fas fa-hourglass-half me-2"></i>Su sesión está por cerrarse</strong>
        </div>
        <div className="modal-sontec-body">
          <p id="aviso-sesion-texto" className="mb-2">
            No hemos detectado actividad en los últimos minutos. Por seguridad, la sesión se cerrará en:
          </p>
          <div className="aviso-sesion-reloj" aria-live="polite">{fmtRestante(restante)}</div>
          <p className="small text-muted mb-0">
            <i className="fas fa-circle-info me-1"></i>Los cambios que no haya guardado se perderán al cerrarse la sesión.
          </p>
        </div>
        <div className="modal-sontec-foot">
          <button type="button" className="btn btn-sm btn-secondary" onClick={() => cerrarSesion(null)}>
            <i className="fas fa-right-from-bracket me-1"></i>Cerrar sesión
          </button>
          <button type="button" className="btn btn-sm btn-primary" onClick={continuar} autoFocus>
            <i className="fas fa-rotate-right me-1"></i>Continuar sesión
          </button>
        </div>
      </div>
    </div>
  );
}
