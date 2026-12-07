// ZONA en SONTEC (mismo criterio que backend/app/services/zona.py).
//
// · Zona del prestador (prestadores.zona): TODAS / RURAL / URBANA (por defecto TODAS).
// · Filtro «Zona» de Nueva NT RCV: se precarga con la zona del prestador. El backend lo traduce a
//   los códigos reales de base_pob_suceptible.zona: RURAL → R1, R2 · URBANA → U1, U2 · TODAS → sin filtro.

// Opciones de zona (prestador y filtro de población de la NT)
// «TODAS» = todas las zonas, sin filtro (antes se llamaba AMBAS)
export const ZONA_TODAS = 'TODAS';
export const OPCIONES_ZONA_PRESTADOR = [ZONA_TODAS, 'RURAL', 'URBANA'];
export const OPCIONES_ZONA_POBLACION = OPCIONES_ZONA_PRESTADOR;

// Ayuda de cada opción (title del select)
export const AYUDA_ZONA = {
  TODAS: 'Todas las zonas: R1, R2, U1, U2',
  RURAL: 'Rural: R1, R2',
  URBANA: 'Urbana: U1, U2',
};

// Valor guardado del prestador → opción del select. Los valores anteriores 'Rural' / 'Urbano'
// se muestran como RURAL / URBANA y el anterior 'AMBAS' como TODAS; vacío o desconocido → TODAS
// (valor por defecto).
export function zonaPrestadorSelect(valor) {
  const z = String(valor || '').trim().toUpperCase();
  if (z === 'URBANO') return 'URBANA';
  return OPCIONES_ZONA_PRESTADOR.includes(z) ? z : ZONA_TODAS;
}

// Zona con que quedó la población de una NT guardada, según sus conteos U1/U2/R1/R2
// (la NT no guarda el filtro): solo rural → RURAL · solo urbana → URBANA · mixta → TODAS.
export function zonaDeNT(datosBasicos) {
  const b = datosBasicos || {};
  const rural = Number(b.pob_r1_rural || 0) + Number(b.pob_r2_disperso || 0);
  const urbana = Number(b.pob_u1_cabecera || 0) + Number(b.pob_u2_centro || 0);
  if (rural && !urbana) return 'RURAL';
  if (urbana && !rural) return 'URBANA';
  return ZONA_TODAS;
}
