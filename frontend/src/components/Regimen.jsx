import { regimenCorto, regimenNombre } from '../utils/regimen';

// Régimen abreviado para las tablas: S (Subsidiado) / C (Contributivo).
// Al pasar el mouse se ve el nombre completo. El valor guardado no cambia.
export default function Regimen({ valor }) {
  const c = regimenCorto(valor);
  if (c === 'S') return <span className="badge bg-info text-dark" title={regimenNombre(valor)}>S</span>;
  if (c === 'C') return <span className="badge bg-warning text-dark" title={regimenNombre(valor)}>C</span>;
  return <span className="text-muted">{c}</span>;
}
