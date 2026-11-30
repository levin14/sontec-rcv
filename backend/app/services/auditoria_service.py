"""Registro en auditoria_log (trazabilidad)."""
import json
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session


def _a_json(valor):
    """Convierte los tipos que devuelve PostgreSQL y que json no conoce
    (NUMERIC → Decimal, fechas/horas) para poder guardar el registro en JSONB."""
    if isinstance(valor, Decimal):
        return int(valor) if valor == valor.to_integral_value() else float(valor)
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    return str(valor)


def _dumps(d: dict | None) -> str | None:
    return json.dumps(d, default=_a_json, ensure_ascii=False) if d else None


def registrar(db: Session, id_usuario: int | None, tabla: str, id_registro: int,
              accion: str, despues: dict | None = None, antes: dict | None = None) -> None:
    db.execute(
        text("""INSERT INTO auditoria_log (id_usuario, tabla, id_registro, accion, antes, despues, created_at)
                VALUES (:u, :t, :r, :a, CAST(:antes AS JSONB), CAST(:despues AS JSONB), NOW())"""),
        {
            "u": id_usuario, "t": tabla, "r": id_registro, "a": accion,
            "antes": _dumps(antes),
            "despues": _dumps(despues),
        },
    )
