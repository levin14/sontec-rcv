// Componentes y utilidades de las cargas en 3 pasos (estructura → datos → cruce con la base), compartidos por
// Carga de Bases de Población (AdminBases) y «Actualizar tarifas» (Modificar Tecnologías):
//   · BarraAvanceCarga: barra de avance REAL con las marcas de cada paso (marcas configurables).
//   · ESTADO_PASO: etiqueta y estilo del estado de cada paso (validado / con errores / no ejecutado).
//   · MAX_FILAS_TABLA y AvisoRecorte: tope de filas dibujadas en las tablas del reporte.
//   · descargarCSV: descarga una lista de objetos como CSV (separador «;», con BOM para Excel).

// ─── Barra de avance de «Cargar» ───
// Marcas del proceso: los 3 pasos de validación y la inserción («Carga», al cierre del paso 3).
// `paso` coincide con el que informa el backend (4 = inserción de los registros).
export const MARCAS_CARGA = [
  { paso: 1, titulo: 'Paso 1', detalle: 'Estructura' },
  { paso: 2, titulo: 'Paso 2', detalle: 'Datos' },
  { paso: 3, titulo: 'Paso 3', detalle: 'Cruce con la BD' },
  { paso: 4, titulo: 'Carga', detalle: 'Registros' },
];
// La subida del archivo ocupa el primer 5 % de la barra; el proceso del backend, el 95 % restante
const PESO_SUBIDA = 5;

// Estado de cada marca: ok (terminada), actual (en curso), error (se detuvo ahí) o pendiente
function estadoMarca(paso, a) {
  if (a.estado === 'ok') return 'ok';
  // Si el backend informó en qué paso falló, se usa ese; si no (error de red o interno), el último en curso
  const detenido = a.estado === 'error' ? (a.pasoFallido || a.paso || 1) : null;
  if (detenido) return paso < detenido ? 'ok' : paso === detenido ? 'error' : 'pendiente';
  return paso < a.paso ? 'ok' : paso === a.paso ? 'actual' : 'pendiente';
}

/**
 * Barra de avance REAL de la carga: el porcentaje y el mensaje vienen del backend (filas leídas,
 * filas validadas, filas cruzadas, lotes insertados). Muestra el paso actual y, al final, el 100 %
 * o el paso en que se detuvo (en rojo).
 */
export function BarraAvanceCarga({ avance, marcas = MARCAS_CARGA, etiqueta = 'Avance de la carga' }) {
  const pct = avance.estado === 'ok' ? 100
    : avance.fase === 'subida' ? (avance.subida * PESO_SUBIDA) / 100
    : PESO_SUBIDA + (avance.porcentaje * (100 - PESO_SUBIDA)) / 100;
  const corriendo = avance.estado === 'corriendo';
  return (
    <div className="carga-avance mt-2" role="status" aria-live="polite">
      <ol className="carga-pasos">
        {marcas.map(m => {
          const e = estadoMarca(m.paso, avance);
          return (
            <li key={m.paso} className={`carga-paso ${e}`}>
              <span className="carga-paso-icono">
                {e === 'ok' ? <i className="fas fa-check"></i>
                  : e === 'error' ? <i className="fas fa-xmark"></i>
                  : e === 'actual' ? <span className="spinner-border spinner-border-sm"></span>
                  : m.paso <= 3 ? m.paso : <i className={`fas ${m.icono || 'fa-database'}`}></i>}
              </span>
              <span className="carga-paso-txt"><strong>{m.titulo}</strong><small>{m.detalle}</small></span>
            </li>);
        })}
      </ol>
      <div className="progress carga-barra" role="progressbar" aria-label={etiqueta}
           aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
        <div className={`progress-bar${avance.estado === 'error' ? ' error' : ''}${corriendo ? ' progress-bar-striped progress-bar-animated' : ''}`}
             style={{ width: `${pct}%` }}>{Math.round(pct)} %</div>
      </div>
      <div className={`small mt-1 ${avance.estado === 'error' ? 'text-danger' : 'text-muted'}`}>{avance.mensaje}</div>
    </div>
  );
}

// Etiqueta y estilo del estado de cada paso en el modal de resultado
export const ESTADO_PASO = {
  validado: { texto: 'Validado', icono: 'fa-circle-check text-success', badge: 'bg-success-subtle text-success border border-success-subtle' },
  con_errores: { texto: 'Con errores', icono: 'fa-circle-xmark text-danger', badge: 'bg-danger-subtle text-danger border border-danger-subtle' },
  no_ejecutado: { texto: 'No ejecutado', icono: 'fa-circle-minus text-muted', badge: 'bg-light text-muted border' },
};

// Máximo de filas que se DIBUJAN en cada tabla del modal: con archivos grandes (p. ej. recargar
// 100.000 filas, todas duplicadas) pintarlas todas congela el navegador. El CSV trae TODAS.
export const MAX_FILAS_TABLA = 1000;

// Aviso bajo la tabla cuando hay más filas de las que se muestran (`boton`: el botón de descarga de esa tabla)
export function AvisoRecorte({ total, boton = 'Descargar CSV' }) {
  if (total <= MAX_FILAS_TABLA) return null;
  return (
    <div className="small text-muted mt-1">
      <i className="fas fa-circle-info me-1"></i>
      Se muestran las primeras {MAX_FILAS_TABLA.toLocaleString('es-CO')} de {total.toLocaleString('es-CO')}.
      Use <strong>{boton}</strong> para verlas todas.
    </div>
  );
}

// ─── Utilidad: descarga una lista de objetos como CSV ───
export function descargarCSV(nombre, encabezados, filas) {
  const data = [encabezados.map(h => h.label),
    ...filas.map(r => encabezados.map(h => r[h.key]))];
  const csv = data.map(row => row.map(c => `"${String(c ?? '').replace(/"/g, '""')}"`).join(';')).join('\n');
  const url = window.URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url; a.download = nombre;
  document.body.appendChild(a); a.click(); a.remove();
  window.URL.revokeObjectURL(url);
}
