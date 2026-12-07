"""Cálculos de la Nota Técnica según la Plantilla_Nota_Tecnica_2027_V2 (hoja NT_RCV).

  · nt_cv_catalogo_servicios.sexo  VARCHAR(10) NOT NULL DEFAULT 'AMBOS'
      Columna D (SEXO) de la V2: AMBOS | FEMENINO | MASCULINO (la Pob.Esp. cuenta solo ese sexo).
  · Catálogo de TARIFAS POR CUPS: tarifa_referencia (VALOR UNITARIO, columna N) queda igual en todos
      los registros de un mismo CUPS, sembrada con el VALOR UNITARIO de NT_RCV de la V2 (30 CUPS).
      «Modificar Tecnologías» la mantiene igual en todo el CUPS; Concertación la ajusta por NT.
  · Frecuencias de referencia del catálogo (12 meses) recalculadas con la fórmula de la V2:
      K = MIN(12; REDONDEAR.MAS(12 / divisor)) → BIENAL pasa de 0,5 a 1.
  · NT EDITABLES (En proyección / Devuelta): sus servicios toman la tarifa del catálogo por CUPS y se
      recalculan con la función única (O = N × L; medicamentos por período). Las enviadas, concertadas
      o contratadas conservan sus valores hasta que se vuelvan a editar.

Idempotente (IF NOT EXISTS / UPDATE con los mismos valores): se puede aplicar sola, como la 0007.
El recálculo usa la función ÚNICA de app.services.calculo_servicio (no se repite la fórmula en SQL);
en modo «--sql» (sin conexión) solo se genera la parte SQL.

Revision ID: 0008_nt_plantilla_v2
Revises: 0007_version_concertacion
"""
from alembic import context, op
from sqlalchemy import text

revision = "0008_nt_plantilla_v2"
down_revision = "0007_version_concertacion"
branch_labels = None
depends_on = None

# VALOR UNITARIO por CUPS de la hoja NT_RCV de la Plantilla 2027 V2 (columna N, filas 28–591)
TARIFAS_V2 = {
    "881202": 200000, "881332": 70000, "890301": 18000, "890303": 25000, "890306": 22000,
    "890308": 22000, "890309": 0, "890328": 60000, "890344": 0, "890366": 45000,
    "890368": 72000, "890374": 23000, "890376": 23000, "895101": 40000, "902210": 14000,
    "903026": 35000, "903427": 45000, "903803": 20000, "903815": 20000, "903816": 20000,
    "903818": 25000, "903835": 13500, "903841": 12000, "903859": 7000, "903864": 5000,
    "903868": 15000, "903876": 12000, "903895": 12000, "904912": 36800, "907106": 10000,
}

ESTADOS_EDITABLES = ("EN_CREACION", "DEVUELTA")      # app.core.ciclo_nt.EDITABLE_EN[PROYECCION]

SQL_UPGRADE = """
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
  FROM (VALUES {valores}) AS v(cups, tarifa)
 WHERE TRIM(c.codigo_cups) = v.cups AND c.tarifa_referencia IS DISTINCT FROM v.tarifa;
""".format(valores=", ".join(f"('{c}', {t})" for c, t in TARIFAS_V2.items()))

SQL_DOWNGRADE = """
ALTER TABLE nt_cv_catalogo_servicios DROP CONSTRAINT IF EXISTS chk_catalogo_servicios_sexo;
ALTER TABLE nt_cv_catalogo_servicios DROP COLUMN IF EXISTS sexo;
"""


def recalcular(conexion) -> dict:
    """Frecuencias de referencia del catálogo y NT editables con la función única de la V2."""
    from sqlalchemy.orm import Session

    from app.repositories.nota_items_repository import NotaItemsRepository
    from app.services.calculo_servicio import frecuencias_referencia

    # 1) Frecuencias de referencia del catálogo (12 meses) según su periodicidad
    for (gpc,) in conexion.execute(text("SELECT DISTINCT frec_gpc FROM nt_cv_catalogo_servicios")).all():
        fa, fm = frecuencias_referencia(gpc)
        conexion.execute(text("UPDATE nt_cv_catalogo_servicios SET frec_anual = :fa, frec_mensual = :fm "
                              "WHERE frec_gpc IS NOT DISTINCT FROM :g"), {"fa": fa, "fm": fm, "g": gpc})
    # 2) NT editables: tarifa del catálogo por CUPS y recálculo de costos y totales
    ids = [r[0] for r in conexion.execute(text(
        "SELECT id FROM notas_tecnicas WHERE estado = ANY(:e) ORDER BY id"), {"e": list(ESTADOS_EDITABLES)})]
    conexion.execute(text("""
        UPDATE nt_cv_servicios_nt s SET tarifa = c.tarifa_referencia
          FROM nt_cv_catalogo_servicios c
         WHERE c.id = s.id_catalogo AND s.id_nota_tecnica = ANY(:ids)
           AND s.tarifa IS DISTINCT FROM c.tarifa_referencia"""), {"ids": ids})
    sesion = Session(bind=conexion)          # se une a la transacción de la migración
    try:
        repo = NotaItemsRepository(sesion)
        totales = {i: repo.recalcular_totales(i)["valor_total"] for i in ids}
        sesion.flush()
    finally:
        sesion.close()
    return totales


def upgrade() -> None:
    op.execute(SQL_UPGRADE)
    if not context.is_offline_mode():
        recalcular(op.get_bind())


def downgrade() -> None:
    # Las tarifas y los valores recalculados no se revierten (no se guardaron los anteriores)
    op.execute(SQL_DOWNGRADE)
