// Píldora de cumplimiento con el color del semáforo (verde / amarillo / rojo).
// `valor`: porcentaje (o null si no hay programado); `semaforo`: el que calcula el backend.
export const fmtPct = (v) => (v == null ? '—'
  : Number(v).toLocaleString('es-CO', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %');

export default function Semaforo({ valor, semaforo, titulo }) {
  if (valor == null) return <span className="sem sem-na" title={titulo || 'Sin programado: no aplica'}>N/A</span>;
  return <span className={`sem sem-${semaforo || 'na'}`} title={titulo}>{fmtPct(valor)}</span>;
}
