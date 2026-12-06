-- ============================================================================
-- SONTEC · Cálculos de la Nota Técnica según la Plantilla 2027 V2 (hoja NT_RCV)
-- ----------------------------------------------------------------------------
--   · nt_cv_catalogo_servicios.sexo: columna D (SEXO) de la V2 (AMBOS | FEMENINO | MASCULINO).
--   · Catálogo de tarifas por CUPS: tarifa_referencia = VALOR UNITARIO de NT_RCV V2 (30 CUPS),
--     igual en todos los registros de un mismo CUPS.
-- Equivale a la parte SQL de la migración alembic 0008_nt_plantilla_v2. El recálculo de las
-- frecuencias de referencia y de las NT editables (En proyección / Devuelta) usa la función única
-- de Python: aplíquelo con la migración (alembic upgrade 0008_nt_plantilla_v2).
-- No recrea tablas. Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

ALTER TABLE nt_cv_catalogo_servicios
    ADD COLUMN IF NOT EXISTS sexo VARCHAR(10) NOT NULL DEFAULT 'AMBOS';
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_catalogo_servicios_sexo') THEN
        ALTER TABLE nt_cv_catalogo_servicios ADD CONSTRAINT chk_catalogo_servicios_sexo
            CHECK (sexo IN ('AMBOS', 'FEMENINO', 'MASCULINO'));
    END IF;
END $$;
UPDATE nt_cv_catalogo_servicios c SET tarifa_referencia = v.tarifa
  FROM (VALUES ('881202', 200000), ('881332', 70000), ('890301', 18000), ('890303', 25000), ('890306', 22000), ('890308', 22000), ('890309', 0), ('890328', 60000), ('890344', 0), ('890366', 45000), ('890368', 72000), ('890374', 23000), ('890376', 23000), ('895101', 40000), ('902210', 14000), ('903026', 35000), ('903427', 45000), ('903803', 20000), ('903815', 20000), ('903816', 20000), ('903818', 25000), ('903835', 13500), ('903841', 12000), ('903859', 7000), ('903864', 5000), ('903868', 15000), ('903876', 12000), ('903895', 12000), ('904912', 36800), ('907106', 10000)) AS v(cups, tarifa)
 WHERE TRIM(c.codigo_cups) = v.cups AND c.tarifa_referencia IS DISTINCT FROM v.tarifa;

COMMIT;
