/**
 * Celda «Prestador» de los listados de NT (Notas Técnicas RCV, Concertación, Evaluación NT,
 * NT Evaluadas): nombre del prestador y, debajo, su código de habilitación en texto pequeño y
 * gris para diferenciarlo del nombre.
 *
 *  - nombre: razón social del prestador (se recorta con «…» si no cabe).
 *  - codigo: código de habilitación del prestador de la NT (si no hay, solo se ve el nombre).
 *  - ancho:  ancho máximo en px (tablas de ancho libre). En tablas de ancho fijo (.tabla-fija)
 *            se omite: el ancho lo da el <colgroup>.
 *  - className: clases extra de la celda (p. ej. «celda-corta»).
 * Al pasar el mouse se ven el nombre completo y el código.
 */
export default function CeldaPrestador({ nombre, codigo, ancho, className = '' }) {
  return (
    <td className={className} title={codigo ? `${nombre} · ${codigo}` : nombre}
        style={ancho ? { maxWidth: ancho, overflow: 'hidden', whiteSpace: 'nowrap' } : undefined}>
      <span className="d-block" style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{nombre}</span>
      {codigo && (
        <small className="d-block text-muted" style={{ fontSize: '.7rem', lineHeight: 1.2 }}>{codigo}</small>
      )}
    </td>
  );
}
