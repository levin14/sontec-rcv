/**
 * Control de la sesión del lado del cliente: CIERRE POR INACTIVIDAD.
 *
 * Si el usuario no hace nada (mouse, teclado, clic, scroll, navegación ni peticiones a la API)
 * durante MINUTOS_INACTIVIDAD, la sesión se cierra y se vuelve al login con el mensaje
 * «Sesión cerrada por inactividad». SEGUNDOS_AVISO antes se muestra un aviso para continuar.
 *
 * La hora de la última actividad se comparte entre pestañas (localStorage): trabajar en una
 * pestaña mantiene viva la sesión en las demás, y si se cierra en una se cierra en todas.
 * Es independiente de la expiración del token (JWT_EXPIRA_HORAS = 8 en el backend): si el token
 * vence o deja de ser válido, la API responde 401 y se cierra la sesión con su propio mensaje.
 */

// ── Parámetros (ajustables) ──
export const MINUTOS_INACTIVIDAD = 20;            // minutos sin actividad para cerrar la sesión
export const SEGUNDOS_AVISO = 120;                // aviso previo: 2 minutos antes del cierre
export const MS_INACTIVIDAD = MINUTOS_INACTIVIDAD * 60 * 1000;
export const MS_AVISO = SEGUNDOS_AVISO * 1000;

// Evento del navegador que avisa que la API rechazó el token (401): lo atiende components/ControlSesion.jsx
export const EVENTO_SESION_EXPIRADA = 'sontec:sesion-expirada';

// Motivos de cierre (los muestra el login)
export const MOTIVOS_CIERRE = {
  inactividad: `Su sesión se cerró por inactividad (${MINUTOS_INACTIVIDAD} minutos sin actividad). Inicie sesión nuevamente.`,
  expirada: 'Su sesión expiró o ya no es válida. Inicie sesión nuevamente.',
  otra_pestana: 'La sesión se cerró desde otra pestaña del navegador.',
};

const CLAVE_ACTIVIDAD = 'sontec_ultima_actividad';   // ms de la última actividad (todas las pestañas)
const CLAVE_MOTIVO = 'sontec_motivo_cierre';         // por qué se cerró (para las demás pestañas)
const ESCRITURA_CADA_MS = 5000;                      // no escribir en localStorage en cada mousemove

const leerGuardada = () => Number(localStorage.getItem(CLAVE_ACTIVIDAD)) || 0;
// Arranca con la última actividad guardada: si se reabre el sistema tras más de 20 minutos sin
// uso (pestaña cerrada, equipo suspendido), la sesión se cierra al cargar.
let ultima = leerGuardada() || Date.now();
let ultimaEscrita = 0;

/** Registra actividad del usuario. forzar = escribir ya en localStorage (las demás pestañas lo ven al instante). */
export function registrarActividad(forzar = false) {
  ultima = Date.now();
  if (forzar || ultima - ultimaEscrita >= ESCRITURA_CADA_MS) {
    localStorage.setItem(CLAVE_ACTIVIDAD, String(ultima));
    ultimaEscrita = ultima;
  }
}

/** Última actividad en CUALQUIER pestaña (ms). */
export const ultimaActividad = () => Math.max(ultima, leerGuardada());

/** Guarda (o borra) el motivo del cierre, para que las demás pestañas lo muestren. */
export function guardarMotivoCierre(motivo) {
  if (motivo) localStorage.setItem(CLAVE_MOTIVO, motivo);
  else localStorage.removeItem(CLAVE_MOTIVO);
}
export const motivoCierreGuardado = () => localStorage.getItem(CLAVE_MOTIVO);

/** Avisa a la aplicación que la API rechazó el token (401). */
export const avisarSesionExpirada = () => window.dispatchEvent(new Event(EVENTO_SESION_EXPIRADA));
