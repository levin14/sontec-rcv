-- ============================================================================
-- SONTEC · Plantilla Excel asignada a cada prestador
-- ----------------------------------------------------------------------------
--   · prestadores.plantilla: QUÉ plantilla oficial de Nota Técnica se usa al descargar
--     el Excel de las NT de ese prestador («Descargar NT-RCV (Excel)»).
--   · Valores: 'PLANTILLA 1' | 'PLANTILLA 2' | 'PLANTILLA 3' o NULL (sin asignar).
--     Sin asignar → se usa la plantilla oficial actual «Plantilla Nota Tecnica 2027 V1.xlsx».
--   · Los archivos van en backend/app/data/plantilla_oficial/ con el nombre exacto
--     «PLANTILLA 1.xlsx», «PLANTILLA 2.xlsx» y «PLANTILLA 3.xlsx».
-- No recrea la tabla. Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

ALTER TABLE prestadores ADD COLUMN IF NOT EXISTS plantilla VARCHAR(20);

-- Solo los tres valores permitidos (o NULL)
ALTER TABLE prestadores DROP CONSTRAINT IF EXISTS ck_prestadores_plantilla;
ALTER TABLE prestadores ADD CONSTRAINT ck_prestadores_plantilla
    CHECK (plantilla IS NULL OR plantilla IN ('PLANTILLA 1', 'PLANTILLA 2', 'PLANTILLA 3'));

COMMENT ON COLUMN prestadores.plantilla IS
    'Plantilla Excel de NT asignada: PLANTILLA 1 | PLANTILLA 2 | PLANTILLA 3 (NULL = plantilla oficial actual)';

COMMIT;
