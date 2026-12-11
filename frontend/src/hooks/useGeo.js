import { useCallback, useEffect, useMemo, useState } from 'react';
import { getGeo } from '../api/geo';

/**
 * Catálogo ÚNICO de departamentos y municipios para TODOS los selectores y filtros del sistema.
 * Fuente: backend/app/data/departamentos_municipios.json (GET /api/catalogos/geo; sin internet).
 * Se pide UNA sola vez por sesión del navegador y se comparte entre pantallas (caché en memoria).
 *
 *   const { departamentos, municipiosDe } = useGeo();
 *   departamentos          → ['AMAZONAS', 'CALDAS', …, 'NARIÑO', …]
 *   municipiosDe('Nariño') → ['ALDANA', …] (comparación normalizada; [] si no existe)
 *   codigoDaneDe('Nariño') → '52' (2 dígitos DANE del departamento; '' si no lo tiene)
 */

// Normalización para COMPARAR (la misma regla del backend, geo_catalogo.norm):
// sin tildes (Ñ → N), espacios simples y en mayúsculas.
export const normGeo = (s) => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '')
  .trim().replace(/\s+/g, ' ').toUpperCase();

let promesa = null;   // caché compartida: una sola petición aunque varias pantallas lo usen
function cargarGeo() {
  if (!promesa) {
    promesa = getGeo()
      .then(r => (r.success ? r.data.departamentos : []))
      .catch(() => { promesa = null; return []; });   // si falla, se reintenta la próxima vez
  }
  return promesa;
}

export default function useGeo() {
  const [deps, setDeps] = useState([]);
  useEffect(() => {
    let vivo = true;
    cargarGeo().then(d => { if (vivo) setDeps(d); });
    return () => { vivo = false; };
  }, []);
  const departamentos = useMemo(() => deps.map(d => d.nombre), [deps]);
  const municipiosDe = useCallback(
    (dep) => (dep ? deps.find(d => normGeo(d.nombre) === normGeo(dep))?.municipios || [] : []), [deps]);
  const codigoDaneDe = useCallback(
    (dep) => (dep ? deps.find(d => normGeo(d.nombre) === normGeo(dep))?.codigo_dane || '' : ''), [deps]);
  return { departamentos, municipiosDe, codigoDaneDe, cargado: deps.length > 0 };
}
