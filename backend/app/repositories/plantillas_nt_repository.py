"""Acceso a datos de plantillas_nt (Administración › Control plantillas)."""
from sqlalchemy import text
from sqlalchemy.orm import Session


class PlantillasNTRepository:
    def __init__(self, db: Session):
        self.db = db

    def listar(self) -> list[dict]:
        """Plantillas con quién la cargó y el N° de prestadores que la tienen asignada."""
        return [dict(r._mapping) for r in self.db.execute(text("""
            SELECT pl.id, pl.nombre, pl.descripcion, pl.nombre_archivo, pl.ruta_archivo,
                   pl.predeterminada, pl.activa, pl.created_at, pl.cargado_por,
                   CASE WHEN u.id IS NULL THEN NULL
                        ELSE TRIM(u.nombre || ' ' || COALESCE(u.apellido, '')) END AS cargado_por_nombre,
                   (SELECT COUNT(*) FROM prestadores p WHERE p.id_plantilla = pl.id) AS prestadores
            FROM plantillas_nt pl
            LEFT JOIN usuarios u ON u.id = pl.cargado_por
            ORDER BY pl.predeterminada DESC, pl.created_at DESC, pl.id DESC"""))]

    def activas(self) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text("""
            SELECT id, nombre, predeterminada FROM plantillas_nt
            WHERE activa ORDER BY predeterminada DESC, nombre"""))]

    def por_id(self, id_: int) -> dict | None:
        r = self.db.execute(text("SELECT * FROM plantillas_nt WHERE id = :id"), {"id": id_}).first()
        return dict(r._mapping) if r else None

    def predeterminada(self) -> dict | None:
        r = self.db.execute(text("SELECT * FROM plantillas_nt WHERE predeterminada LIMIT 1")).first()
        return dict(r._mapping) if r else None

    def nombre_existe(self, nombre: str) -> bool:
        return self.db.execute(text(
            "SELECT 1 FROM plantillas_nt WHERE LOWER(TRIM(nombre)) = LOWER(TRIM(:n)) LIMIT 1"),
            {"n": nombre}).first() is not None

    def crear(self, d: dict) -> int:
        return int(self.db.execute(text("""
            INSERT INTO plantillas_nt (nombre, descripcion, nombre_archivo, ruta_archivo, predeterminada, activa, cargado_por)
            VALUES (:nombre, :descripcion, :nombre_archivo, :ruta_archivo, :predeterminada, TRUE, :cargado_por)
            RETURNING id"""), d).scalar())

    def cambiar_predeterminada(self, id_: int) -> None:
        # Primero se quita la anterior (índice único parcial: solo una predeterminada)
        self.db.execute(text("UPDATE plantillas_nt SET predeterminada = FALSE WHERE predeterminada AND id <> :id"), {"id": id_})
        self.db.execute(text("UPDATE plantillas_nt SET predeterminada = TRUE WHERE id = :id"), {"id": id_})

    def cambiar_estado(self, id_: int, activa: bool) -> None:
        self.db.execute(text("UPDATE plantillas_nt SET activa = :a WHERE id = :id"), {"a": activa, "id": id_})

    def eliminar(self, id_: int) -> None:
        self.db.execute(text("DELETE FROM plantillas_nt WHERE id = :id"), {"id": id_})

    def prestadores_con_plantilla(self, id_: int) -> int:
        return int(self.db.execute(text("SELECT COUNT(*) FROM prestadores WHERE id_plantilla = :id"), {"id": id_}).scalar())

    def prestadores_sin_plantilla(self) -> int:
        """Prestadores sin plantilla asignada (usan la predeterminada)."""
        return int(self.db.execute(text("SELECT COUNT(*) FROM prestadores WHERE id_plantilla IS NULL")).scalar())
