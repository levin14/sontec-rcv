-- ============================================================================
-- SONTEC · Zona del prestador: «AMBAS» pasa a llamarse «TODAS»
-- ----------------------------------------------------------------------------
-- prestadores.zona guarda TODAS / RURAL / URBANA. Los registros con AMBAS (o la variante
-- AMBOS, con cualquier combinación de mayúsculas o espacios) se actualizan a TODAS.
-- RURAL y URBANA no se tocan. No hay CHECK ni ENUM sobre la zona que ajustar (la validación
-- de valores está en backend/app/services/zona.py).
-- Equivale a la migración alembic 0011_zona_todas.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

UPDATE prestadores SET zona = 'TODAS' WHERE UPPER(TRIM(zona)) IN ('AMBAS', 'AMBOS');

COMMIT;

-- Verificación: no debe quedar AMBAS
SELECT zona, COUNT(*) FROM prestadores GROUP BY zona ORDER BY zona;
