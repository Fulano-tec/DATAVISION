"""Motor de consultas: valida e executa planos estruturados (nunca SQL arbitrário).

Um plano é um dict, vindo do interpretador determinístico ou do modelo de IA. Ele só é
executado depois de validado contra o esquema real do conjunto de dados.
"""
from __future__ import annotations

import pandas as pd

from app.services import analytics_service as an
from app.services.analytics_service import AGG_LABELS, AnalysisError
from app.services.data_processing_service import DataValidationError, FILTER_OPS, filter_mask
from app.utils.formatting import fmt_number

OPERATIONS = ("count_rows", "aggregate", "group_by", "stats", "distribution", "timeseries", "trend",
              "correlation", "quality_summary")
COLUMN_KEYS = ("group_by", "column", "value", "value2", "date")


class QueryError(AnalysisError):
    pass


def validate_plan(plan, df: pd.DataFrame, types: dict) -> dict:
    if not isinstance(plan, dict):
        raise QueryError("Plano de consulta inválido.")
    op = plan.get("operation")
    if op not in OPERATIONS:
        raise QueryError("Operação não permitida.")
    out: dict = {"operation": op, "filters": []}
    for k in COLUMN_KEYS:
        v = plan.get(k)
        if v in (None, ""):
            continue
        if not isinstance(v, str) or v not in df.columns:
            raise QueryError(f"Coluna inexistente no conjunto de dados: {str(v)[:60]}")
        out[k] = v
    agg = plan.get("aggregation") or ("count" if op in ("group_by", "timeseries", "trend") else "sum")
    if agg not in AGG_LABELS:
        raise QueryError("Agregação não permitida.")
    out["aggregation"] = agg
    out["order"] = plan.get("order") if plan.get("order") in ("asc", "desc") else "desc"
    try:
        out["limit"] = max(1, min(int(plan.get("limit") or 10), 100))
    except (TypeError, ValueError):
        raise QueryError("Limite inválido.")
    freq = plan.get("freq") or "auto"
    out["freq"] = freq if freq in ("auto",) + an.FREQS else "auto"
    filters = plan.get("filters") or []
    if not isinstance(filters, list) or len(filters) > 5:
        raise QueryError("Filtros inválidos (máximo 5).")
    for f in filters:
        if not isinstance(f, dict) or f.get("column") not in df.columns or f.get("op") not in FILTER_OPS:
            raise QueryError("Filtro inválido.")
        val = f.get("value")
        if isinstance(val, (list, tuple)):
            val = [str(x)[:200] for x in val][:50]
        elif val is not None:
            val = str(val)[:200]
        out["filters"].append({"column": f["column"], "op": f["op"], "value": val})
    needs = {"aggregate": ["value"], "group_by": ["group_by"], "stats": ["column"], "distribution": ["column"],
             "timeseries": ["date"], "trend": ["date"]}
    for k in needs.get(op, []):
        if k not in out:
            raise QueryError(f"O plano precisa informar '{k}'.")
    return out


def apply_filters(df, filters):
    for f in filters:
        try:
            df = df[filter_mask(df, f["column"], f["op"], f.get("value"))]
        except DataValidationError as e:
            raise QueryError(str(e))
    return df


def _label(agg, value, value2):
    base = f"{value} × {value2}" if value2 else value
    return f"{AGG_LABELS[agg]} de {base}" if base else AGG_LABELS[agg]


def execute_plan(df: pd.DataFrame, types: dict, plan: dict, quality: dict | None = None) -> dict:
    """Executa um plano JÁ validado. Retorna resultado com dados e 'facts' (frases verificáveis)."""
    op = plan["operation"]
    work = apply_filters(df, plan["filters"]) if plan["filters"] else df
    facts: list[str] = []
    res: dict

    if op == "count_rows":
        res = {"rows": len(work), "columns": work.shape[1]}
        facts.append(f"O conjunto possui {fmt_number(len(work))} registro(s) e {work.shape[1]} coluna(s).")
    elif op == "quality_summary":
        if not quality:
            raise QueryError("Relatório de qualidade indisponível.")
        res = {k: quality[k] for k in ("score", "total_rows", "duplicate_rows", "missing_cells", "inconsistent_cells", "affected_columns")}
        res["issues"] = quality["issues"][:8]
        facts.append(f"Pontuação de qualidade: {fmt_number(quality['score'])}/100.")
        facts.append(f"Duplicatas: {fmt_number(quality['duplicate_rows'])}; valores ausentes: {fmt_number(quality['missing_cells'])}; "
                     f"inconsistências: {fmt_number(quality['inconsistent_cells'])}.")
        facts += [i["message"] for i in quality["issues"][:3]]
        if not quality["issues"]:
            facts.append("Nenhum problema relevante foi detectado.")
    elif op == "aggregate":
        agg = plan["aggregation"]
        v = an.value_series(work, types, plan["value"], plan.get("value2"))
        s = v.dropna()
        if agg in ("count", "nunique"):
            val = s.count() if agg == "count" else s.nunique()
        else:
            if s.empty:
                raise QueryError("Não há valores para calcular.")
            val = getattr(s, agg)()
        res = {"aggregation": agg, "value_label": _label(agg, plan["value"], plan.get("value2")), "result": float(val)}
        facts.append(f"{res['value_label']}: {fmt_number(val)}.")
    elif op == "group_by":
        r = an.group_by(work, types, plan["group_by"], plan.get("value"), plan["aggregation"], plan.get("value2"),
                        plan["limit"], plan["order"])
        r["value_label"] = _label(plan["aggregation"], plan.get("value"), plan.get("value2")) if plan.get("value") else "Contagem de registros"
        res = r
        if r["data"]:
            top = r["data"][0]
            word = "Maior" if plan["order"] == "desc" else "Menor"
            facts.append(f"{word} resultado em '{plan['group_by']}': {top['label']} ({fmt_number(top['value'])}) — {r['value_label']}.")
            for item in r["data"][1:3]:
                facts.append(f"Em seguida: {item['label']} ({fmt_number(item['value'])}).")
            if r["total"] is not None:
                facts.append(f"Total geral: {fmt_number(r['total'])} em {r['total_groups']} grupo(s).")
        else:
            facts.append("Nenhum registro encontrado para o agrupamento.")
    elif op == "stats":
        res = an.column_stats(work, types, plan["column"])
        facts.append(f"Estatísticas da coluna '{plan['column']}' ({res['dtype']}): {res['count']} valor(es) preenchido(s).")
        for k, lab in (("mean", "média"), ("median", "mediana"), ("min", "mínimo"), ("max", "máximo"), ("sum", "soma")):
            if res.get(k) is not None and res["dtype"] in an.NUMERIC:
                facts.append(f"{lab.capitalize()}: {fmt_number(res[k])}.")
    elif op == "distribution":
        res = an.distribution(work, types, plan["column"], 10, plan["limit"])
        if res["data"]:
            top = max(res["data"], key=lambda x: x["value"])
            facts.append(f"Faixa/valor mais frequente em '{plan['column']}': {top['label']} ({fmt_number(top['value'])} ocorrência(s)).")
    elif op in ("timeseries", "trend"):
        fn = an.trend if op == "trend" else an.timeseries
        agg = plan["aggregation"] if plan.get("value") else "count"
        res = fn(work, types, plan["date"], plan.get("value"), agg, plan.get("value2"), plan["freq"])
        res["value_label"] = _label(agg, plan.get("value"), plan.get("value2")) if plan.get("value") else "Contagem de registros"
        hi, lo = res["highlights"]["max"], res["highlights"]["min"]
        if hi:
            facts.append(f"Maior valor no período {hi['label']}: {fmt_number(hi['value'])} ({res['value_label']}).")
        if lo and lo != hi:
            facts.append(f"Menor valor no período {lo['label']}: {fmt_number(lo['value'])}.")
        if op == "trend":
            t = res["trend"]
            word = {"up": "crescente", "down": "decrescente", "stable": "estável"}[t["direction"]]
            facts.append(f"Tendência {word} ao longo de {t['periods']} período(s)"
                         + (f", variação de {fmt_number(t['change_pct'])}% entre o primeiro e o último." if t["change_pct"] is not None else "."))
    else:  # correlation
        cols = [c for c in (plan.get("column"), plan.get("value")) if c]
        res = an.correlation(work, types, cols if len(cols) >= 2 else None)
        p = res["pairs"][0]
        facts.append(f"Correlação {p['strength']} {p['direction']} entre '{p['a']}' e '{p['b']}': r = {fmt_number(p['r'])}.")
    return {"operation": op, "data": res, "facts": facts, "rows_considered": len(work)}


def render_answer(result: dict) -> str:
    return " ".join(result["facts"])
