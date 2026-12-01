// ZONA en SONTEC (mismo criterio que backend/app/services/zona.py).
//
// · Zona del prestador (prestadores.zona): AMBAS / RURAL / URBANA (por defecto AMBAS).
// · Filtro «Zona» de Nueva NT RCV: se precarga con la zona del prestador. El backend lo traduce a
//   los códigos reales de base_pob_suceptible.zona: RURAL → R1, R2 · URBANA → U1, U2 · AMBAS → todas.

// Opciones de zona (prestador y filtro de población de la NT)
export const OPCIONES_ZONA_PRESTADOR = ['AMBAS', 'RURAL', 'URBANA'];
export const OPCIONES_ZONA_POBLACION = OPCIONES_ZONA_PRESTADOR;

// Ayuda de cada opción (title del select)
export const AYUDA_ZONA = {
  AMBAS: 'Ambas zonas: R1, R2, U1, U2',
  RURAL: 'Rural: R1, R2',
  URBANA: 'Urbana: U1, U2',
};

// Valor guardado del prestador → opción del select. Los valores anteriores 'Rural' / 'Urbano'
// se muestran como RURAL / URBANA; vacío o desconocido → AMBAS (valor por defecto).
export function zonaPrestadorSelect(valor) {
  const z = String(valor || '').trim().toUpperCase();
  if (z === 'URBANO') return 'URBANA';
  return OPCIONES_ZONA_PRESTADOR.includes(z) ? z : 'AMBAS';
}

// Zona con que quedó la población de una NT guardada, según sus conteos U1/U2/R1/R2
// (la NT no guarda el filtro): solo rural → RURAL · solo urbana → URBANA · mixta → AMBAS.
export function zonaDeNT(datosBasicos) {
  const b = datosBasicos || {};
  const rural = Number(b.pob_r1_rural || 0) + Number(b.pob_r2_disperso || 0);
  const urbana = Number(b.pob_u1_cabecera || 0) + Number(b.pob_u2_centro || 0);
  if (rural && !urbana) return 'RURAL';
  if (urbana && !rural) return 'URBANA';
  return 'AMBAS';
}
