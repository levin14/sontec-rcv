// Filtro por AÑO compartido por: Notas Técnicas RCV, Concertación, Evaluación NT,
// Seguimiento NT y Consulta Población.
// · Opciones 2027–2035 + «Todos». Valor por defecto: 2027 (año con el que inicia SONTEC).
// · El año de una NT es el de su código (NT-RCCVM-2027…); el backend aplica el mismo criterio
//   (backend/app/core/anio_nt.py). «Todos» = '' → no se envía el parámetro `anio`.
export const ANIO_INICIAL = '2027';
export const ANIOS_NT = Array.from({ length: 2035 - 2027 + 1 }, (_, i) => String(2027 + i));

// Agrega `anio` a los parámetros de la consulta solo si hay un año elegido
export const conAnio = (params, anio) => (anio ? { ...params, anio } : params);

export default function FiltroAnio({ valor, onChange, ancho = 110 }) {
  return (
    <select className="form-select form-select-sm" style={{ width: ancho }} value={valor}
            onChange={e => onChange(e.target.value)} aria-label="Año" title="Año de la nota técnica (código NT)">
      {ANIOS_NT.map(a => <option key={a} value={a}>{a}</option>)}
      <option value="">Todos</option>
    </select>
  );
}
