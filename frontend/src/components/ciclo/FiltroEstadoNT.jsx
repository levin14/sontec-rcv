import { ESTADOS_FILTRO, etiquetaEstado } from '../../utils/cicloNT';

/**
 * Filtro por ESTADO de la NT, el MISMO en todos los módulos (Notas Técnicas RCV, Concertación,
 * Evaluación NT y Seguimiento NT).
 * · Opciones y etiquetas salen de la lista canónica (utils/cicloNT.js); cada módulo indica
 *   cuál subconjunto aplica con `modulo` (ESTADOS_FILTRO[modulo]).
 * · Valor = estado REAL de la NT (p. ej. REVISION_PSS), el que se compara/envía al backend.
 * · «Todos los estados» = '' (valor por defecto).
 */
export default function FiltroEstadoNT({ modulo, valor, onChange, ancho = 185 }) {
  const estados = ESTADOS_FILTRO[modulo] || ESTADOS_FILTRO.notas;
  return (
    <select className="form-select form-select-sm" style={{ width: ancho }} value={valor}
            onChange={e => onChange(e.target.value)} aria-label="Estado">
      <option value="">Todos los estados</option>
      {estados.map(e => <option key={e} value={e}>{etiquetaEstado(e)}</option>)}
    </select>
  );
}
