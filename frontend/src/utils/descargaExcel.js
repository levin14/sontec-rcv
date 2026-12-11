/**
 * Descarga de los Excel de una Nota Técnica con el NOMBRE QUE ENVÍA EL BACKEND (Content-Disposition).
 * El backend arma el nombre con una sola función (app/services/nombre_archivo.py):
 *   NT-RCCVM-20270001-52356.xlsx                      «Descargar NT-RCCVM (Excel)»
 *   evaluacion-NT-RCCVM-20270001-52356-2027-T1.xlsx   Excel de la evaluación trimestral
 * donde 52356 es el código DANE del municipio del prestador. Si el prestador no lo tiene, el archivo
 * llega sin ese sufijo y con la cabecera X-Sin-Codigo-Dane: 1 → la pantalla muestra AVISO_SIN_DANE.
 * Solo cambia el nombre del archivo: el Código NT de las pantallas y del Excel no cambia.
 */
export const AVISO_SIN_DANE = 'El prestador no tiene código DANE registrado; regístrelo en Prestadores';

/** Guarda el archivo de una respuesta axios (responseType 'blob'). nombrePorDefecto solo se usa si el
 *  backend no envía el nombre. Devuelve { nombre, sinDane }. */
export function guardarExcel(resp, nombrePorDefecto) {
  const cd = resp.headers?.['content-disposition'] || '';
  const nombre = cd.match(/filename="?([^";]+)"?/)?.[1] || nombrePorDefecto;
  const url = window.URL.createObjectURL(new Blob([resp.data]));
  const a = document.createElement('a');
  a.href = url; a.download = nombre;
  document.body.appendChild(a); a.click(); a.remove();
  window.URL.revokeObjectURL(url);
  return { nombre, sinDane: resp.headers?.['x-sin-codigo-dane'] === '1' };
}
