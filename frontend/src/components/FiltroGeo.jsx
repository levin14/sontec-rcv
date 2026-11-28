import useGeo from '../hooks/useGeo';

/**
 * Filtro de DEPARTAMENTO + MUNICIPIO (dependiente) del catálogo único, el mismo en todo el sistema.
 *   · Dos <select class="form-select form-select-sm"> con «Todos los departamentos» / «Todos los municipios».
 *   · Al cambiar el departamento se limpia el municipio; el municipio se habilita al elegir departamento.
 *   · onChange(depto, mun) recibe los dos valores (nombres del catálogo).
 *   · `col`: envuelve cada select en <div className="col"> (barras de filtros con .row).
 */
export default function FiltroGeo({ depto, mun, onChange, anchoDepto = 205, anchoMun = 190, col = false }) {
  const { departamentos, municipiosDe } = useGeo();
  const municipios = municipiosDe(depto);
  const envolver = (el) => (col ? <div className="col">{el}</div> : el);
  return (
    <>
      {envolver(
        <select className="form-select form-select-sm" style={col ? undefined : { width: anchoDepto }} value={depto}
                onChange={e => onChange(e.target.value, '')} aria-label="Departamento">
          <option value="">Todos los departamentos</option>
          {/* Valor guardado que no está en el catálogo (datos anteriores): se conserva visible */}
          {depto && !departamentos.includes(depto) && <option value={depto}>{depto}</option>}
          {departamentos.map(d => <option key={d} value={d}>{d}</option>)}
        </select>)}
      {envolver(
        <select className="form-select form-select-sm" style={col ? undefined : { width: anchoMun }} value={mun}
                onChange={e => onChange(depto, e.target.value)} aria-label="Municipio"
                disabled={!depto} title={depto ? '' : 'Elija primero un departamento'}>
          <option value="">Todos los municipios</option>
          {mun && !municipios.includes(mun) && <option value={mun}>{mun}</option>}
          {municipios.map(m => <option key={m} value={m}>{m}</option>)}
        </select>)}
    </>
  );
}
