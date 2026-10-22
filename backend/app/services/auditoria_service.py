"""Registro en auditoria_log (trazabilidad)."""
import json
from sqlalchemy import text
from sqlalchemy.orm import Session


def registrar(db: Session, id_usuario: int | None, tabla: str, id_registro: int,
              accion: str, despues: dict | None = None, antes: dict | None = None) -> None:
    db.execute(
        text("""INSERT INTO auditoria_log (id_usuario, tabla, id_registro, accion, antes, despues, created_at)
                VALUES (:u, :t, :r, :a, CAST(:antes AS JSONB), CAST(:despues AS JSONB), NOW())"""),
        {
            "u": id_usuario, "t": tabla, "r": id_registro, "a": accion,
            "antes": json.dumps(antes) if antes else None,
            "despues": json.dumps(despues) if despues else None,
        },
    )
