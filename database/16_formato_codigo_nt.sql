-- ============================================================================
-- SONTEC · Nuevo formato del código de la Nota Técnica
-- ----------------------------------------------------------------------------
--   Antes:  NT-CV-2026-0001
--   Ahora:  NT-RCV-20260001   (prefijo NT-RCV-, año y consecutivo sin guion)
--
-- Convierte TODOS los lugares donde se guarda el código de la NT:
--   1. notas_tecnicas.codigo_nt            (código de la NT)
--   2. notas_tecnicas.snapshot_enviado     (JSON de la versión enviada)
--   3. base_pob_suceptible.user_asignado   (población asignada a la NT)
--   4. base_pob_objeto.user_asignado       (por consistencia)
--   5. auditoria_log.antes / despues       (JSON del historial)
--
-- Es idempotente: solo toca valores con el formato viejo, así que se puede
-- ejecutar más de una vez sin efecto adicional. Ejecutar con el backend detenido.
-- ============================================================================

BEGIN;

-- 1. Código de la NT
UPDATE notas_tecnicas
   SET codigo_nt = regexp_replace(codigo_nt, '^NT-CV-([0-9]{4})-([0-9]+)$', 'NT-RCV-\1\2')
 WHERE codigo_nt ~ '^NT-CV-[0-9]{4}-[0-9]+$';

-- 2. Versión enviada (JSON): reemplaza el código dentro del documento
UPDATE notas_tecnicas
   SET snapshot_enviado = regexp_replace(snapshot_enviado::text,
                              'NT-CV-([0-9]{4})-([0-9]+)', 'NT-RCV-\1\2', 'g')::jsonb
 WHERE snapshot_enviado::text LIKE '%NT-CV-%';

-- 3 y 4. Población marcada con el código de la NT
UPDATE base_pob_suceptible
   SET user_asignado = regexp_replace(user_asignado, '^NT-CV-([0-9]{4})-([0-9]+)$', 'NT-RCV-\1\2')
 WHERE user_asignado ~ '^NT-CV-[0-9]{4}-[0-9]+$';

UPDATE base_pob_objeto
   SET user_asignado = regexp_replace(user_asignado, '^NT-CV-([0-9]{4})-([0-9]+)$', 'NT-RCV-\1\2')
 WHERE user_asignado ~ '^NT-CV-[0-9]{4}-[0-9]+$';

-- 5. Historial de auditoría (JSON)
UPDATE auditoria_log
   SET antes = regexp_replace(antes::text, 'NT-CV-([0-9]{4})-([0-9]+)', 'NT-RCV-\1\2', 'g')::jsonb
 WHERE antes::text LIKE '%NT-CV-%';

UPDATE auditoria_log
   SET despues = regexp_replace(despues::text, 'NT-CV-([0-9]{4})-([0-9]+)', 'NT-RCV-\1\2', 'g')::jsonb
 WHERE despues::text LIKE '%NT-CV-%';

COMMIT;

-- Verificación: todas deben dar 0
SELECT 'notas_tecnicas.codigo_nt'       AS columna, COUNT(*) FROM notas_tecnicas      WHERE codigo_nt LIKE 'NT-CV-%'
UNION ALL SELECT 'notas_tecnicas.snapshot_enviado', COUNT(*) FROM notas_tecnicas      WHERE snapshot_enviado::text LIKE '%NT-CV-%'
UNION ALL SELECT 'base_pob_suceptible.user_asignado', COUNT(*) FROM base_pob_suceptible WHERE user_asignado LIKE 'NT-CV-%'
UNION ALL SELECT 'base_pob_objeto.user_asignado',  COUNT(*) FROM base_pob_objeto     WHERE user_asignado LIKE 'NT-CV-%'
UNION ALL SELECT 'auditoria_log',                  COUNT(*) FROM auditoria_log       WHERE antes::text LIKE '%NT-CV-%' OR despues::text LIKE '%NT-CV-%';
