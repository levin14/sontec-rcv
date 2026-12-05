// Aviso de «sin población pendiente por asignar a notas técnicas», igual en todo el sistema.
// Solo presentación: el valor de la población pendiente llega ya calculado y aquí no se recalcula.
// Uso: sinPendiente(valor) ? <AvisoSinPendiente /> : <strong>{número}</strong>
//  - valor > 0 → cada pantalla muestra el número como siempre.
//  - valor = 0 → en lugar del «0» se muestra este aviso.

export const MSJ_SIN_PENDIENTE = 'No hay población pendiente por asignar a notas técnicas';

// true solo cuando el valor es exactamente 0. Si aún no llega (null/undefined/''), NO se
// considera cero: así no se muestra el aviso mientras cargan los datos.
export const sinPendiente = (valor) =>
  valor !== null && valor !== undefined && valor !== '' && Number(valor) === 0;

// corto: texto reducido para espacios angostos (tarjeta KPI, botón indicador); el mensaje
// completo queda siempre en el title (tooltip).
// plano: sin fondo ni borde, hereda el color y el tamaño del contenedor (p. ej. dentro de un botón).
export default function AvisoSinPendiente({ corto = false, plano = false, className = '' }) {
  return (
    <span className={`aviso-sin-pendiente ${plano ? 'aviso-plano' : ''} ${className}`}
          title={MSJ_SIN_PENDIENTE} role="status">
      <i className="fas fa-circle-info"></i>
      {corto ? 'Sin población pendiente por asignar' : MSJ_SIN_PENDIENTE}
    </span>
  );
}
