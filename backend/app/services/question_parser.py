"""Interpretador determinístico de perguntas em português → plano de consulta."""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from app.services import analytics_service as an

QUALITY_WORDS = {"inconsistente", "inconsistencia", "duplicado", "duplicata", "ausente", "faltante", "qualidade",
                 "vazio", "atencao", "problema", "erro", "sujo", "limpeza"}
TIME_WORDS = {"mes", "mese", "mensal", "dia", "diario", "ano", "anual", "semana", "semanal", "evolucao",
              "tendencia", "periodo", "tempo", "historico", "trimestre", "trimestral", "cronologico"}
TREND_WORDS = {"tendencia", "evolucao", "crescendo", "crescimento", "cresceu", "queda"}
MAX_WORDS = {"maior", "mais", "melhor", "top", "maximo", "principal", "mais alto"}
MIN_WORDS = {"menor", "menos", "pior", "minimo", "ultimo"}
REVENUE_WORDS = {"faturamento", "receita", "venda", "arrecadacao", "faturou", "lucro"}
SOLD_WORDS = {"vendido", "vendida"}


def _norm(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _tokens(t: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", _norm(t))]


def _mentioned(question_tokens: list[str], columns) -> list[str]:
    found = []
    for c in columns:
        ct = _tokens(str(c).replace("_", " "))
        if ct and all(t in question_tokens for t in ct):
            found.append((min(question_tokens.index(t) for t in ct), -len(ct), c))
    return [c for _, _, c in sorted(found)]


def interpret_question(question: str, df: pd.DataFrame, types: dict) -> dict:
    """Retorna {'plan': dict|None, 'message': str}. Nunca inventa colunas."""
    qt = _tokens(question)
    qs = set(qt)
    mentions = _mentioned(qt, df.columns)
    k = an.classify(df, types)
    num_cols = [c for c in df.columns if types[c] in an.NUMERIC]
    m_num = [c for c in mentions if types[c] in an.NUMERIC]
    m_cat = [c for c in mentions if types[c] in ("text", "boolean")]
    dates = [c for c in df.columns if types[c] == "datetime"]
    asc = bool(qs & MIN_WORDS) and not (qs & MAX_WORDS)

    def fail(msg=None):
        cols = ", ".join(map(str, list(df.columns)[:12]))
        return {"plan": None, "message": msg or (
            "Não consegui interpretar a pergunta com as regras determinísticas. "
            f"Colunas disponíveis: {cols}. Exemplos: 'Qual a média de <coluna>?', 'Qual <categoria> tem maior <valor>?', "
            "'Existem valores inconsistentes?', 'Quais meses tiveram maior movimentação?'. "
            "Com a IA configurada, perguntas mais livres também são aceitas.")}

    if qs & QUALITY_WORDS:
        return {"plan": {"operation": "quality_summary"}, "message": ""}
    if ("quanto" in qs or "quantas" in qs or "quantos" in qs or "total" in qs) and ({"registro", "linha", "entrada"} & qs):
        return {"plan": {"operation": "count_rows"}, "message": ""}
    if "correlacao" in qs or "relacao" in qs:
        cols = m_num[:2]
        plan = {"operation": "correlation"}
        if len(cols) == 2:
            plan.update(column=cols[0], value=cols[1])
        return {"plan": plan, "message": ""}

    # medida: coluna citada > conceito
    value = value2 = None
    agg = None
    if m_num:
        value = m_num[0]
    elif qs & REVENUE_WORDS:
        value, value2 = an.revenue_spec(k["measures"] or num_cols)
    elif qs & SOLD_WORDS:
        value = an.find_by_hints(num_cols, an.QTY_HINTS)
    if "media" in qs or "medio" in qs:
        agg = "mean"
    elif "mediana" in qs:
        agg = "median"
    elif {"soma", "total", "faturamento", "receita", "arrecadacao"} & qs:
        agg = "sum"
    elif {"maximo", "maior"} & qs and not m_cat:
        agg = "max"
    elif {"minimo", "menor"} & qs and not m_cat:
        agg = "min"

    # série temporal
    if qs & TIME_WORDS:
        if not dates:
            return fail("Não há coluna de data no conjunto, então não consigo analisar por período.")
        freq = "D" if qs & {"dia", "diario"} else "W" if qs & {"semana", "semanal"} else "Y" if qs & {"ano", "anual"} \
            else "Q" if qs & {"trimestre", "trimestral"} else "M" if qs & {"mes", "mese", "mensal"} else "auto"
        plan = {"operation": "trend" if qs & TREND_WORDS else "timeseries", "date": dates[0], "freq": freq,
                "aggregation": "sum" if value else "count"}
        if value:
            plan.update(value=value, value2=value2)
        return {"plan": plan, "message": ""}

    # agrupamento: categoria citada
    if m_cat or (not value and k["categories"] and (MAX_WORDS | MIN_WORDS) & qs and not agg):
        by = (m_cat or k["categories"])[0]
        plan = {"operation": "group_by", "group_by": by, "order": "asc" if asc else "desc", "limit": 10}
        if value:
            plan.update(value=value, value2=value2, aggregation="mean" if agg == "mean" else "sum")
        elif qs & SOLD_WORDS:
            plan["aggregation"] = "count"
        else:
            plan["aggregation"] = "count"
        return {"plan": plan, "message": ""}

    if value and agg:
        return {"plan": {"operation": "aggregate", "value": value, "value2": value2, "aggregation": agg}, "message": ""}
    if value and (qs & {"resumo", "estatistica", "descricao"}):
        return {"plan": {"operation": "stats", "column": value}, "message": ""}
    if value and not value2:
        return {"plan": {"operation": "stats", "column": value}, "message": ""}
    if qs & {"distribuicao", "histograma"} and m_num:
        return {"plan": {"operation": "distribution", "column": m_num[0]}, "message": ""}
    return fail()
