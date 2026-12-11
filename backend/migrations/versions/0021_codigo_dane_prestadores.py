"""Código DANE del municipio del prestador.

Agrega prestadores.codigo_dane VARCHAR(5) (texto: conserva el cero, «05001») con la restricción de
exactamente 5 dígitos (NULL permitido) y lo llena con los 5 primeros dígitos del código de habilitación
cuando sus 2 primeros dígitos son los del departamento del prestador. Se usa en el nombre de los Excel
de la NT (NT-RCCVM-20270001-52356.xlsx); el Código NT no cambia.
Idempotente (no sobrescribe un código ya registrado). Equivale a database/47_codigo_dane_prestadores.sql.

Revision ID: 0021_codigo_dane_prestadores
Revises: 0020_modalidad_pago_pob_objeto
"""
from alembic import op

revision = "0021_codigo_dane_prestadores"
down_revision = "0020_modalidad_pago_pob_objeto"
branch_labels = None
depends_on = None

# Código DANE de 2 dígitos de cada departamento (nombre normalizado: sin tildes, Ñ → N), igual que el script 47
DANE_DEPARTAMENTOS = {
    "ANTIOQUIA": "05", "ATLANTICO": "08", "BOGOTA": "11", "BOGOTA D.C.": "11", "BOGOTA DC": "11",
    "BOGOTA, D.C.": "11", "BOLIVAR": "13", "BOYACA": "15", "CALDAS": "17", "CAQUETA": "18", "CAUCA": "19",
    "CESAR": "20", "CORDOBA": "23", "CUNDINAMARCA": "25", "CHOCO": "27", "HUILA": "41", "LA GUAJIRA": "44",
    "GUAJIRA": "44", "MAGDALENA": "47", "META": "50", "NARINO": "52", "NORTE DE SANTANDER": "54",
    "QUINDIO": "63", "RISARALDA": "66", "SANTANDER": "68", "SUCRE": "70", "TOLIMA": "73",
    "VALLE DEL CAUCA": "76", "VALLE": "76", "ARAUCA": "81", "CASANARE": "85", "PUTUMAYO": "86",
    "SAN ANDRES": "88", "SAN ANDRES Y PROVIDENCIA": "88",
    "ARCHIPIELAGO DE SAN ANDRES, PROVIDENCIA Y SANTA CATALINA": "88",
    "AMAZONAS": "91", "GUAINIA": "94", "GUAVIARE": "95", "VAUPES": "97", "VICHADA": "99",
}


def upgrade() -> None:
    op.execute("ALTER TABLE prestadores ADD COLUMN IF NOT EXISTS codigo_dane VARCHAR(5)")
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint
                            WHERE conname = 'ck_prestadores_codigo_dane' AND conrelid = 'prestadores'::regclass) THEN
                ALTER TABLE prestadores
                    ADD CONSTRAINT ck_prestadores_codigo_dane CHECK (codigo_dane ~ '^[0-9]{5}$');
            END IF;
        END $$""")
    op.execute("""COMMENT ON COLUMN prestadores.codigo_dane IS
        'Código DANE del municipio del prestador (5 dígitos, texto: conserva el cero). Va en el nombre de los Excel de la NT (script 47).'""")
    valores = ", ".join(f"('{n}', '{c}')" for n, c in DANE_DEPARTAMENTOS.items())
    op.execute(f"""
        UPDATE prestadores p
           SET codigo_dane = LEFT(TRIM(p.codigo_habilitacion), 5)
          FROM (VALUES {valores}) AS d(nombre, codigo)
         WHERE p.codigo_dane IS NULL
           AND TRIM(p.codigo_habilitacion) ~ '^[0-9]{{5}}'
           AND d.nombre = UPPER(TRANSLATE(TRIM(p.departamento), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))
           AND d.codigo = LEFT(TRIM(p.codigo_habilitacion), 2)""")


def downgrade() -> None:
    op.execute("ALTER TABLE prestadores DROP CONSTRAINT IF EXISTS ck_prestadores_codigo_dane")
    op.execute("ALTER TABLE prestadores DROP COLUMN IF EXISTS codigo_dane")
