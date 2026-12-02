"""Estatísticas, agrupamentos, séries temporais, correlações e gráficos automáticos (módulo puro)."""
from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

from app.services.data_processing_service import frame_types
from app.utils.serialization import to_native

AGGS = ("sum", "mean", "median", "min", "max", "count", "nunique")
AGG_LABELS = {"sum": "Soma", "mean": "Média", "median": "Mediana", "min": "Mínimo", "max": "Máximo",
              "count": "Contagem", "nunique": "Valores distintos"}
FREQS = ("D", "W", "M", "Q", "Y")
NUMERIC = ("integer", "float")


class AnalysisError(ValueError):
    """Erro de análise com mensagem segura para o usuário."""


def _norm(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()


def _check(df, col, label="Coluna"):
    if col is None or col not in df.columns:
        raise AnalysisError(f"{label} inexistente: {str(col)[:80]}")


def _numeric(df, types, col):
    _check(df, col)
    if types[col] not in NUMERIC:
        raise AnalysisError(f"A coluna '{col}' não é numérica.")


def value_series(df, types, value, value2=None) -> pd.Series:
    _numeric(df, types, value)
    s = df[value].astype("float64")
    if value2:
        _numeric(df, types, value2)
        s = s * df[value2].astype("float64")
    return s


# ------------------------------------------------------------- descritivas
def column_stats(df: pd.DataFrame, types: dict, col: str) -> dict:
    _check(df, col)
    s, t = df[col], types[col]
    n, miss = int(s.notna().sum()), int(s.isna().sum())
    out: dict = {"column": col, "dtype": t, "count": n, "missing": miss}
    if t in NUMERIC:
        v = s.dropna().astype("float64")
        if len(v):
            mode = v.mode()
            out.update(sum=v.sum(), mean=v.mean(), median=v.median(), mode=mode.iloc[0] if len(mode) else None,
                       min=v.min(), max=v.max(), std=v.std() if len(v) > 1 else None,
                       q1=v.quantile(0.25), q3=v.quantile(0.75))
    elif t == "datetime":
        v = s.dropna()
        if len(v):
            out.update(min=v.min(), max=v.max(), span_days=int((v.max() - v.min()).days))
    elif t == "boolean":
        out.update(true_count=int((s == True).sum()), false_count=int((s == False).sum()))  # noqa: E712
    else:
        vc = s.dropna().astype(str).value_counts()
        out.update(unique=int(vc.size), mode=vc.index[0] if len(vc) else None,
                   top_values=[{"label": k, "value": int(v)} for k, v in vc.head(5).items()])
    return to_native(out)


def describe_dataset(df: pd.DataFrame, types: dict) -> dict:
    return {"rows": len(df), "columns": [column_stats(df, types, c) for c in df.columns]}


# ------------------------------------------------------------- agrupamento
def group_by(df, types, by, value=None, agg="count", value2=None, limit=20, order="desc") -> dict:
    _check(df, by, "Coluna de agrupamento")
    if types[by] in ("datetime", "float"):
        raise AnalysisError(f"Não é possível agrupar pela coluna '{by}' ({types[by]}); use distribuição ou série temporal.")
    if agg not in AGGS:
        raise AnalysisError("Agregação não permitida.")
    if order not in ("asc", "desc"):
        order = "desc"
    limit = max(1, min(int(limit), 100))
    if value is None:
        if agg not in ("count",):
            raise AnalysisError("Informe a coluna de valor para esta agregação.")
        res = df.groupby(by, dropna=True).size()
    else:
        v = value_series(df, types, value, value2) if (types.get(value) in NUMERIC) else None
        if v is None:
            if agg not in ("count", "nunique"):
                raise AnalysisError(f"A coluna '{value}' não é numérica.")
            _check(df, value)
            v = df[value]
        res = pd.DataFrame({"k": df[by], "v": v}).dropna(subset=["k"]).groupby("k", dropna=True)["v"].agg(agg)
    res = res.sort_values(ascending=(order == "asc"), kind="stable")
    total = float(res.sum()) if agg in ("sum", "count") else None
    data = [{"label": str(k), "value": to_native(v)} for k, v in res.head(limit).items()]
    return to_native({"by": by, "value": value, "value2": value2, "aggregation": agg, "order": order,
                      "total_groups": int(res.size), "shown": len(data), "total": total, "data": data})


def distribution(df, types, col, bins=10, limit=15) -> dict:
    _check(df, col)
    t = types[col]
    if t in NUMERIC:
        v = df[col].dropna().astype("float64")
        if v.empty:
            raise AnalysisError(f"A coluna '{col}' não possui valores.")
        bins = max(2, min(int(bins), 50))
        counts, edges = np.histogram(v, bins=bins)
        data = [{"label": f"{round(edges[i], 2):g} – {round(edges[i + 1], 2):g}", "value": int(counts[i])}
                for i in range(len(counts))]
        return to_native({"column": col, "kind": "histogram", "data": data, "count": int(len(v))})
    if t == "datetime":
        raise AnalysisError("Use a série temporal para colunas de data.")
    vc = df[col].dropna().astype(str).value_counts()
    limit = max(1, min(int(limit), 50))
    data = [{"label": k, "value": int(v)} for k, v in vc.head(limit).items()]
    rest = int(vc.iloc[limit:].sum())
    if rest:
        data.append({"label": "Outros", "value": rest})
    return to_native({"column": col, "kind": "categorical", "data": data, "count": int(vc.sum()), "distinct": int(vc.size)})


def auto_freq(series: pd.Series) -> str:
    span = (series.max() - series.min()).days
    return "D" if span <= 90 else "M" if span <= 1500 else "Y"


def timeseries(df, types, date, value=None, agg="count", value2=None, freq="auto") -> dict:
    _check(df, date, "Coluna de data")
    if types[date] != "datetime":
        raise AnalysisError(f"A coluna '{date}' não é uma data.")
    if agg not in AGGS:
        raise AnalysisError("Agregação não permitida.")
    d = df[date].dropna()
    if d.empty:
        raise AnalysisError(f"A coluna '{date}' não possui datas válidas.")
    if freq == "auto":
        freq = auto_freq(d)
    if freq not in FREQS:
        raise AnalysisError("Frequência inválida (use D, W, M, Q, Y ou auto).")
    per = df[date].dt.to_period(freq)
    if value is None:
        if agg != "count":
            raise AnalysisError("Informe a coluna de valor para esta agregação.")
        res = per.dropna().value_counts().sort_index()
    else:
        v = value_series(df, types, value, value2)
        work = pd.DataFrame({"p": per, "v": v}).dropna(subset=["p"])
        res = work.groupby("p")["v"].agg(agg)
    full = pd.period_range(res.index.min(), res.index.max(), freq=freq)
    if len(full) > 1000:
        raise AnalysisError("Muitos períodos; escolha uma frequência maior (M, Q ou Y).")
    res = res.reindex(full, fill_value=0 if agg in ("sum", "count", "nunique") else np.nan)
    data = [{"label": str(p), "value": to_native(v)} for p, v in res.items()]
    valid = [x for x in data if x["value"] is not None]
    hi = max(valid, key=lambda x: x["value"]) if valid else None
    lo = min(valid, key=lambda x: x["value"]) if valid else None
    return to_native({"date": date, "value": value, "value2": value2, "freq": freq, "aggregation": agg,
                      "data": data, "highlights": {"max": hi, "min": lo}})


def trend(df, types, date, value=None, agg="count", value2=None, freq="auto") -> dict:
    ts = timeseries(df, types, date, value, agg, value2, freq)
    pts = [p for p in ts["data"] if p["value"] is not None]
    if len(pts) < 3:
        raise AnalysisError("São necessários ao menos 3 períodos para identificar tendência.")
    y = np.array([p["value"] for p in pts], dtype=float)
    x = np.arange(len(y))
    slope = float(np.polyfit(x, y, 1)[0])
    scale = float(np.mean(np.abs(y))) or 1.0
    rel = slope * (len(y) - 1) / scale
    direction = "stable" if abs(rel) < 0.05 else ("up" if slope > 0 else "down")
    first, last = float(y[0]), float(y[-1])
    pct = ((last - first) / abs(first) * 100) if first else None
    ts.update(trend={"direction": direction, "slope_per_period": slope, "first": first, "last": last,
                     "change_pct": pct, "periods": len(y)})
    return to_native(ts)


def correlation(df, types, columns=None) -> dict:
    cols = columns or [c for c in df.columns if types[c] in NUMERIC]
    for c in cols:
        _numeric(df, types, c)
    cols = cols[:12]
    if len(cols) < 2:
        raise AnalysisError("São necessárias ao menos 2 colunas numéricas para calcular correlação.")
    corr = df[cols].astype("float64").corr(min_periods=3)
    pairs = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            r = corr.loc[a, b]
            if pd.notna(r):
                ar = abs(r)
                pairs.append({"a": a, "b": b, "r": float(r),
                              "strength": "forte" if ar >= 0.7 else "moderada" if ar >= 0.4 else "fraca",
                              "direction": "positiva" if r > 0 else "negativa"})
    if not pairs:
        raise AnalysisError("Não há observações suficientes para calcular correlações.")
    pairs.sort(key=lambda p: -abs(p["r"]))
    return to_native({"columns": cols, "matrix": corr.values.tolist(), "pairs": pairs})


# --------------------------------------------------------------- sugestões
MEASURE_HINTS = ["faturamento", "receita", "total", "valor", "venda", "revenue", "amount", "sales", "preco", "price", "quantidade", "qtd", "quantity", "qty"]
PRICE_HINTS = ["preco", "price", "valor_unit", "unitario"]
QTY_HINTS = ["quantidade", "qtd", "quantity", "qty", "unidades"]


def find_by_hints(cols: list[str], hints: list[str]) -> str | None:
    for h in hints:
        for c in cols:
            if h in _norm(c):
                return c
    return None


ID_TOKENS = {"id", "codigo", "cod", "numero", "num", "uuid", "chave", "key"}


def _is_id_like(df, c, types) -> bool:
    """Coluna inteira, quase toda única e com nome de identificador (palavras inteiras, não substrings)."""
    n = df[c].notna().sum()
    if not (n > 0 and types[c] == "integer" and df[c].nunique() / n > 0.95):
        return False
    tokens = [t for t in re.split(r"[^a-z0-9]+", _norm(c)) if t]
    return any(t in ID_TOKENS or (len(t) > 2 and t.endswith("id")) for t in tokens)


def classify(df, types) -> dict:
    n = max(len(df), 1)
    cats, measures, dates = [], [], []
    for c in df.columns:
        t = types[c]
        nn = int(df[c].notna().sum())
        if t == "datetime":
            dates.append(c)
        elif t in NUMERIC:
            if not _is_id_like(df, c, types):
                measures.append(c)
        elif t in ("text", "boolean") and nn and df[c].nunique() <= 50 and df[c].nunique() / nn <= 0.5:
            cats.append(c)
    return {"categories": cats, "measures": measures, "dates": dates}


def revenue_spec(measures: list[str]):
    """Retorna (value, value2) para faturamento: coluna de total ou preço×quantidade."""
    direct = find_by_hints(measures, ["faturamento", "receita", "revenue", "total", "valor_total", "amount", "sales"])
    if direct:
        return direct, None
    p, q = find_by_hints(measures, PRICE_HINTS), find_by_hints(measures, QTY_HINTS)
    if p and q and p != q:
        return p, q
    return None, None


def auto_suggestions(df, types) -> list[dict]:
    k = classify(df, types)
    cats, meas, dates = k["categories"], k["measures"], k["dates"]
    out: list[dict] = []
    rv, rv2 = revenue_spec(meas)
    main = rv or (find_by_hints(meas, MEASURE_HINTS) or (meas[0] if meas else None))
    value, value2 = (rv, rv2) if rv else (main, None)
    for c in cats[:3]:
        out.append({"id": f"cnt-{c}", "title": f"Registros por {c}", "kind": "group_by",
                    "params": {"by": c, "agg": "count", "limit": 10}})
        if value:
            lab = "Faturamento" if rv2 else f"Soma de {value}"
            out.append({"id": f"sum-{c}", "title": f"{lab} por {c}", "kind": "group_by",
                        "params": {"by": c, "value": value, "value2": value2, "agg": "sum", "limit": 10}})
    for d in dates[:1]:
        out.append({"id": f"ts-{d}", "title": f"Registros ao longo do tempo ({d})", "kind": "timeseries",
                    "params": {"date": d, "agg": "count", "freq": "auto"}})
        if value:
            out.append({"id": f"tsv-{d}", "title": f"Evolução de {'faturamento' if rv2 else value}", "kind": "timeseries",
                        "params": {"date": d, "value": value, "value2": value2, "agg": "sum", "freq": "auto"}})
            out.append({"id": f"tr-{d}", "title": f"Tendência de {'faturamento' if rv2 else value}", "kind": "trend",
                        "params": {"date": d, "value": value, "value2": value2, "agg": "sum", "freq": "auto"}})
    if len(meas) >= 2:
        out.append({"id": "corr", "title": "Correlação entre colunas numéricas", "kind": "correlation", "params": {}})
    for m in meas[:2]:
        out.append({"id": f"dist-{m}", "title": f"Distribuição de {m}", "kind": "distribution", "params": {"column": m, "bins": 10}})
    return out


def run_analysis(df, types, kind: str, params: dict) -> dict:
    p = params or {}
    try:
        if kind == "stats":
            return column_stats(df, types, p.get("column"))
        if kind == "describe":
            return describe_dataset(df, types)
        if kind == "group_by":
            return group_by(df, types, p.get("by"), p.get("value"), p.get("agg", "count"), p.get("value2"),
                            p.get("limit", 20), p.get("order", "desc"))
        if kind == "distribution":
            return distribution(df, types, p.get("column"), p.get("bins", 10), p.get("limit", 15))
        if kind == "timeseries":
            return timeseries(df, types, p.get("date"), p.get("value"), p.get("agg", "count"), p.get("value2"), p.get("freq", "auto"))
        if kind == "trend":
            return trend(df, types, p.get("date"), p.get("value"), p.get("agg", "count"), p.get("value2"), p.get("freq", "auto"))
        if kind == "correlation":
            return correlation(df, types, p.get("columns"))
    except (KeyError, TypeError) as e:  # parâmetros malformados
        raise AnalysisError("Parâmetros de análise inválidos.") from e
    raise AnalysisError("Tipo de análise não suportado.")


def auto_charts(df, types, max_charts: int = 4) -> list[dict]:
    """Gera especificações de gráfico a partir das sugestões. Retorna [] se não houver dados suficientes."""
    charts: list[dict] = []
    if df.empty:
        return charts
    for s in auto_suggestions(df, types):
        if len(charts) >= max_charts:
            break
        try:
            if s["kind"] == "group_by":
                r = run_analysis(df, types, "group_by", s["params"])
                kind = "pie" if (s["params"]["agg"] == "count" and 2 <= len(r["data"]) <= 6) else "bar"
            elif s["kind"] == "timeseries":
                r = run_analysis(df, types, "timeseries", s["params"])
                kind = "line"
            elif s["kind"] == "distribution":
                r = run_analysis(df, types, "distribution", s["params"])
                kind = "bar"
            else:
                continue
        except AnalysisError:
            continue
        if r["data"]:
            charts.append({"id": s["id"], "title": s["title"], "kind": kind, "data": r["data"]})
    return charts
