// Total de filas de una tabla, con el mismo formato en todo el sistema: «Total: 108 registros».
// Se ubica en el <span className="ms-auto small text-muted"> de la barra de cada tabla.
// Solo presentación: «total» es el conteo de los datos ya cargados (con filtros/búsqueda aplicados,
// refleja las filas resultantes). «detalle» es un texto opcional (p. ej. el rango de la página).
const fmt = (n) => Number(n || 0).toLocaleString('es-CO');

export default function TotalFilas({ total, cargando = false, detalle, className = '' }) {
  return (
    <span className={`ms-auto small text-muted text-nowrap ${className}`}>
      {cargando
        ? <><span className="spinner-border spinner-border-sm me-1"></span>Cargando…</>
        : <>Total: <strong className="text-body">{fmt(total)}</strong> {Number(total) === 1 ? 'registro' : 'registros'}
            {detalle && <> · {detalle}</>}</>}
    </span>
  );
}
