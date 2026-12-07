"""Dashboard: los indicadores cuadran con la base de datos."""
from sqlalchemy import text

from tests.conftest import assert_estandar


def _dash(client, h):
    return assert_estandar(client.get("/api/dashboard", headers=h), 200)["data"]


def test_totales_cuadran_con_la_bd(client, db, h_admin):
    d = _dash(client, h_admin)
    total, costo = db.execute(text("""SELECT COUNT(*), COALESCE(SUM(COALESCE(valor_total_servicios,0)
                                      + COALESCE(valor_total_medicamentos,0)),0) FROM notas_tecnicas""")).one()
    assert d["total_nt"] == total and d["costo_total"] == int(costo)
    assert 0 <= d["costo_contrato"] <= d["costo_total"] and 0 <= d["nt_concertadas"] <= d["total_nt"]
    assert sum(e["n"] for e in d["por_estado"]) == d["total_nt"]
    # Población: los grupos suman el total; el régimen también
    p = d["poblacion"]
    assert p["asignada"] + p["en_nt"] + p["pendiente"] == p["total"]
    assert sum(r["n"] for r in d["por_regimen"]) == p["total"]
    # Siempre 6 meses, del más antiguo al actual
    assert len(d["nt_por_mes"]) == 6 and [m["mes"] for m in d["nt_por_mes"]] == sorted(m["mes"] for m in d["nt_por_mes"])

