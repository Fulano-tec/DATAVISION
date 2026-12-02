import pytest

from app.services import analytics_service as an
from app.tests.helpers import sales_typed


def test_column_stats_numeric():
    df, types, _ = sales_typed()
    s = an.column_stats(df, types, "Quantidade")
    assert s["sum"] == 51 and s["min"] == 1 and s["max"] == 20 and s["median"] == 4.5 and s["count"] == 8


def test_group_by_revenue_uses_price_times_quantity():
    df, types, _ = sales_typed()
    r = an.group_by(df, types, "Produto", "Preço", "sum", value2="Quantidade", limit=10)
    top = r["data"][0]
    # Teclado: 89*2 + 89*1 = 267 ; Mouse: 49.9*8 = 399.2
    assert top["label"] == "Mouse" and top["value"] == pytest.approx(399.2)
    assert r["total"] == pytest.approx(2.5 * 30 + 15.9 * 10 + 49.9 * 8 + 89 * 3)


def test_group_by_rules():
    df, types, _ = sales_typed()
    assert an.group_by(df, types, "Categoria", agg="count")["data"][0]["value"] == 4
    with pytest.raises(an.AnalysisError):
        an.group_by(df, types, "Data", agg="count")
    with pytest.raises(an.AnalysisError):
        an.group_by(df, types, "Categoria", "Produto", "sum")
    with pytest.raises(an.AnalysisError):
        an.group_by(df, types, "Inexistente")


def test_timeseries_monthly_and_trend():
    df, types, _ = sales_typed()
    ts = an.timeseries(df, types, "Data", "Quantidade", "sum", freq="M")
    assert [p["label"] for p in ts["data"]] == ["2024-01", "2024-02", "2024-03"]
    assert [p["value"] for p in ts["data"]] == [14, 5, 32]
    assert ts["highlights"]["max"]["label"] == "2024-03"
    tr = an.trend(df, types, "Data", "Quantidade", "sum", freq="M")
    assert tr["trend"]["direction"] in ("up", "down", "stable") and tr["trend"]["periods"] == 3
    with pytest.raises(an.AnalysisError):
        an.timeseries(df, types, "Produto")


def test_correlation_and_distribution():
    df, types, _ = sales_typed()
    c = an.correlation(df, types)
    assert len(c["pairs"]) == 1 and -1 <= c["pairs"][0]["r"] <= 1
    d = an.distribution(df, types, "Preço", bins=4)
    assert sum(x["value"] for x in d["data"]) == 8
    d2 = an.distribution(df, types, "Produto")
    assert sum(x["value"] for x in d2["data"]) == 8


def test_suggestions_and_charts_use_real_data():
    df, types, _ = sales_typed()
    sug = an.auto_suggestions(df, types)
    kinds = {s["kind"] for s in sug}
    assert {"group_by", "timeseries", "correlation", "distribution"} <= kinds
    charts = an.auto_charts(df, types)
    assert charts and all(c["data"] for c in charts)
    empty = df.iloc[0:0]
    assert an.auto_charts(empty, types) == []
