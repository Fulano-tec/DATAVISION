"""Relatório de qualidade dos dados (módulo puro)."""
from __future__ import annotations

import pandas as pd

from app.services.data_processing_service import logical_type


def _severity(pct: float) -> str:
    return "high" if pct > 50 else "medium" if pct > 10 else "low"


def build_quality_report(df: pd.DataFrame, invalid_counts: dict[str, int] | None = None) -> dict:
    invalid_counts = invalid_counts or {}
    n_rows, n_cols = df.shape
    total_cells = n_rows * n_cols
    issues: list[dict] = []
    columns: list[dict] = []
    affected: set[str] = set()
    missing_total = int(df.isna().sum().sum()) if total_cells else 0
    dup = int(df.duplicated().sum()) if n_rows else 0
    empty_cols = [c for c in df.columns if n_rows and df[c].isna().all()]
    tot_invalid = tot_out = tot_date = tot_ws = tot_case = 0

    for c in df.columns:
        s = df[c]
        t = logical_type(s)
        miss = int(s.isna().sum())
        miss_pct = round(100 * miss / n_rows, 2) if n_rows else 0.0
        info = {"name": c, "dtype": t, "missing": miss, "missing_pct": miss_pct,
                "unique": int(s.nunique()), "invalid": int(invalid_counts.get(c, 0)), "problems": 0}

        if c in empty_cols:
            affected.add(c)
            info["problems"] += 1
            issues.append({"type": "empty_column", "severity": "high", "column": c, "count": n_rows,
                           "message": f"A coluna '{c}' está totalmente vazia.",
                           "suggestion": {"operation": "drop_empty_columns", "params": {}}})
        elif miss:
            affected.add(c)
            info["problems"] += 1
            if t in ("integer", "float"):
                sug = {"operation": "fill_missing", "params": {"columns": [c], "strategy": "median"}}
            else:
                sug = {"operation": "fill_missing", "params": {"columns": [c], "strategy": "constant", "value": "Não informado"}} if t == "text" else None
            issues.append({"type": "missing_values", "severity": _severity(miss_pct), "column": c, "count": miss,
                           "message": f"{miss} valor(es) ausente(s) na coluna '{c}' ({miss_pct}%).", "suggestion": sug})

        inv = int(invalid_counts.get(c, 0))
        if inv:
            tot_invalid += inv
            affected.add(c)
            info["problems"] += 1
            issues.append({"type": "invalid_type", "severity": "medium", "column": c, "count": inv,
                           "message": f"{inv} valor(es) da coluna '{c}' não são compatíveis com o tipo {t} e foram tratados como ausentes.",
                           "suggestion": None})

        if t in ("integer", "float"):
            vals = s.dropna().astype(float)
            if len(vals) >= 8:
                q1, q3 = vals.quantile(0.25), vals.quantile(0.75)
                iqr = q3 - q1
                if iqr > 0:
                    n_out = int(((vals < q1 - 1.5 * iqr) | (vals > q3 + 1.5 * iqr)).sum())
                    if n_out:
                        tot_out += n_out
                        affected.add(c)
                        info["problems"] += 1
                        issues.append({"type": "outliers", "severity": "low", "column": c, "count": n_out,
                                       "message": f"{n_out} possível(is) valor(es) atípico(s) em '{c}' (fora de 1,5×IQR).",
                                       "suggestion": None})
        elif t == "datetime":
            years = s.dropna().dt.year
            n_bad = int(((years < 1900) | (years > 2100)).sum())
            if n_bad:
                tot_date += n_bad
                affected.add(c)
                info["problems"] += 1
                issues.append({"type": "date_out_of_range", "severity": "medium", "column": c, "count": n_bad,
                               "message": f"{n_bad} data(s) fora do intervalo plausível (1900–2100) em '{c}'.",
                               "suggestion": None})
        elif t == "text":
            nn = s.dropna().astype(str)
            if len(nn):
                ws = int(((nn != nn.str.strip()) | nn.str.contains(r"\s{2,}", regex=True)).sum())
                if ws:
                    tot_ws += ws
                    affected.add(c)
                    info["problems"] += 1
                    issues.append({"type": "text_format", "severity": "low", "column": c, "count": ws,
                                   "message": f"{ws} valor(es) de '{c}' com espaços extras.",
                                   "suggestion": {"operation": "standardize_text", "params": {"columns": [c], "mode": "trim"}}})
                if nn.nunique() <= 200:
                    groups: dict[str, dict[str, int]] = {}
                    for raw, cnt in nn.value_counts().items():
                        groups.setdefault(" ".join(raw.split()).lower(), {})[raw] = int(cnt)
                    n_case = sum(sum(g.values()) - max(g.values()) for g in groups.values() if len(g) > 1)
                    if n_case:
                        tot_case += n_case
                        affected.add(c)
                        info["problems"] += 1
                        issues.append({"type": "case_variants", "severity": "low", "column": c, "count": n_case,
                                       "message": f"{n_case} valor(es) de '{c}' com variações de maiúsculas/minúsculas ou espaços (ex.: 'sp' e 'SP').",
                                       "suggestion": {"operation": "standardize_text", "params": {"columns": [c], "mode": "title"}}})
        columns.append(info)

    if dup:
        issues.append({"type": "duplicates", "severity": "medium" if dup / max(n_rows, 1) > 0.01 else "low",
                       "column": None, "count": dup, "message": f"{dup} registro(s) duplicado(s) encontrado(s).",
                       "suggestion": {"operation": "remove_duplicates", "params": {}}})

    inconsistent = tot_invalid + tot_out + tot_date + tot_ws + tot_case
    if total_cells:
        penalty = (40 * missing_total / total_cells + 25 * dup / max(n_rows, 1)
                   + 25 * min(1.0, 5 * inconsistent / total_cells) + 10 * len(empty_cols) / max(n_cols, 1))
        score = round(max(0.0, min(100.0, 100 - penalty)), 1)
    else:
        score = 0.0
    order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: (order[i["severity"]], -i["count"]))
    return {
        "total_rows": n_rows, "total_columns": n_cols, "total_cells": total_cells,
        "missing_cells": missing_total,
        "missing_pct": round(100 * missing_total / total_cells, 2) if total_cells else 0.0,
        "duplicate_rows": dup, "empty_columns": empty_cols, "invalid_cells": tot_invalid,
        "outlier_cells": tot_out, "date_range_cells": tot_date, "text_format_cells": tot_ws,
        "case_variant_cells": tot_case, "inconsistent_cells": inconsistent,
        "affected_columns": sorted(affected), "columns": columns, "issues": issues, "score": score,
    }
