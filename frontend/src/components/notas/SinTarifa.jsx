// Ítems de la NT SIN TARIFA: las NT se generan con VALOR UNITARIO (servicios) y COSTO UNITARIO
// (medicamentos) en 0; se asignan después con «Actualizar tarifas» (Modificar Tecnologías) o «Asignar
// tarifa» (Concertación). Mientras tanto, la fila suma $0 y se marca en las tablas con «Sin tarifa».
// Lo usan: tablas de servicios y medicamentos (Nueva NT, Editar NT, Concertación), encabezado de la
// sección de ítems (contador) y el modal «Enviar a concertación».

export const AYUDA_SIN_TARIFA = 'Tarifa pendiente: asígnela en Modificar Tecnologías › Actualizar tarifas';

/** true si el valor unitario / costo unitario no está asignado (0, vacío o nulo). */
export const sinTarifa = (valor) => !(Number(valor) > 0);

/** Celda «Sin tarifa» (gris, con el ícono de etiqueta y la ayuda en el tooltip). */
export function MarcaSinTarifa() {
  return (
    <span className="text-muted text-nowrap" style={{ fontSize: '.68rem' }} title={AYUDA_SIN_TARIFA}>
      <i className="fas fa-tag me-1"></i>Sin tarifa
    </span>
  );
}

const plural = (n, uno, varios) => `${n.toLocaleString('es-CO')} ${n === 1 ? uno : varios}`;

/** «N servicios y M medicamentos sin tarifa» (no se muestra si no hay ninguno). */
export function ContadorSinTarifa({ servicios = 0, medicamentos = 0, className = 'ms-auto' }) {
  if (!servicios && !medicamentos) return null;
  return (
    <span className={`badge bg-warning-subtle text-warning-emphasis border border-warning-subtle fw-normal ${className}`}
          style={{ fontSize: '.72rem' }} title={AYUDA_SIN_TARIFA}>
      <i className="fas fa-tag me-1"></i>
      {plural(servicios, 'servicio', 'servicios')} y {plural(medicamentos, 'medicamento', 'medicamentos')} sin tarifa
    </span>
  );
}
