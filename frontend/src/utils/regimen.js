// Régimen en las TABLAS de SONTEC: se muestra abreviado (S / C) en lugar de
// "Subsidiado" / "Contributivo". Solo cambia lo que se ve: el valor real que
// viene de la base de datos (y los filtros que se envían al backend) no se tocan.

// "SUBSIDIADO" / "Subsidiado" → "S" · "CONTRIBUTIVO" → "C" · vacío → "—"
export function regimenCorto(regimen) {
  const r = String(regimen || '').trim().toUpperCase();
  if (!r) return '—';
  if (r.startsWith('S')) return 'S';
  if (r.startsWith('C')) return 'C';
  return r;   // otro régimen (p. ej. especial): se deja tal cual
}

// Nombre completo para el tooltip de la celda ("Subsidiado" / "Contributivo")
export function regimenNombre(regimen) {
  const r = String(regimen || '').trim();
  return r ? r.charAt(0).toUpperCase() + r.slice(1).toLowerCase() : '';
}
