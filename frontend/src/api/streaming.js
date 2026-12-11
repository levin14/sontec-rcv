import api from './client';
import { registrarActividad, avisarSesionExpirada, guardarMotivoCierre } from '../utils/sesion';

/**
 * POST multipart con respuesta en streaming NDJSON (procesos que INFORMAN EL AVANCE: Carga de Bases de
 * Población y «Actualizar tarifas» de Modificar Tecnologías).
 * El backend responde en streaming NDJSON: una línea { success, data, message, code } por evento.
 *   onSubida(porcentaje)  → avance de la SUBIDA del archivo (0–100).
 *   onAvance(data)        → cada evento { tipo:'progreso', paso, etapa, porcentaje, mensaje }.
 * Devuelve (Promise) la respuesta estándar FINAL: la del resultado ({ data: { tipo:'resultado', … } })
 * o la de error (p. ej. 403/422 antes de empezar, o 500 si algo falló durante la carga).
 * Se usa XMLHttpRequest (y no fetch) porque informa también el avance de la subida.
 *   ruta: ruta de la API (p. ej. '/admin/cargas/procesar'); fd: FormData con el archivo y los campos.
 */
export function procesarNDJSON(ruta, fd, { onSubida, onAvance } = {}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${api.defaults.baseURL}${ruta}`);
    const token = localStorage.getItem('sontec_token');
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    registrarActividad();                     // iniciar la carga es actividad del usuario

    let leido = 0;          // caracteres de la respuesta ya procesados
    let final = null;       // última respuesta que no es de avance (resultado o error)
    // Procesa las líneas COMPLETAS que hayan llegado (la última puede venir a medias)
    const procesarLineas = (hastaElFinal = false) => {
      const texto = xhr.responseText || '';
      const fin = hastaElFinal ? texto.length : texto.lastIndexOf('\n') + 1;
      if (fin <= leido) return;
      texto.slice(leido, fin).split('\n').forEach(linea => {
        if (!linea.trim()) return;
        try {
          const j = JSON.parse(linea);
          if (j?.data?.tipo === 'progreso') onAvance?.(j.data);
          else final = j;
        } catch { /* línea incompleta o no JSON: se ignora */ }
      });
      leido = fin;
    };

    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onSubida?.(Math.round((e.loaded / e.total) * 100)); };
    xhr.upload.onload = () => onSubida?.(100);
    xhr.onprogress = () => procesarLineas();
    xhr.onload = () => {
      procesarLineas(true);
      // Errores ANTES de empezar (401/403/422…): el backend responde un JSON estándar normal
      // 401 = token vencido o inválido: se cierra la sesión y se vuelve al login (como en api/client.js)
      if (xhr.status === 401) {
        guardarMotivoCierre('expirada');
        localStorage.removeItem('sontec_token'); localStorage.removeItem('sontec_user');
        avisarSesionExpirada();
      }
      resolve(final || { success: false, data: null, code: xhr.status,
                         message: 'La conexión terminó antes de recibir el resultado del proceso.' });
    };
    xhr.onerror = () => reject(Object.assign(new Error('Network Error'), { code: 'ERR_NETWORK' }));
    xhr.send(fd);
  });
}
