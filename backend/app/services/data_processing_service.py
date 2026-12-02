"""Inferência de tipos, construção do DataFrame tipado e transformações de dados.

Módulo puro (sem dependência de web/banco) para facilitar testes.
Tipos lógicos: integer, float, boolean, datetime, text.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

LOGICAL_TYPES = ("integer", "float", "boolean", "datetime", "text")
TRUE_VALUES = {"true", "sim", "yes", "verdadeiro", "s", "y"}
FALSE_VALUES = {"false", "nao", "não", "no", "falso", "n"}
DATE_RE = r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}"
_DATE_FORMATS = [
    "%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y", "%Y/%m/%d",
    "%d.%m.%Y", "%Y-%m-%d %H:%M",
]


class DataValidationError(ValueError):
    """Erro de validação em operações sobre dados (mensagem segura para o usuário)."""


# ----------------------------------------------------------------- parsing
def normalize_raw(df: pd.DataFrame) -> pd.DataFrame:
    """Converte tudo para string e transforma células vazias/espaços em ausentes."""
    out = {}
    for c in df.columns:
        s = df[c].astype("string")
        out[c] = s.replace(r"^\s*$", pd.NA, regex=True)
    return pd.DataFrame(out)


def parse_numeric(s: pd.Series) -> pd.Series:
    """Converte strings em float. Aceita 'R$ 1.234,56', '1,5', '1,234.56' e '12.5'."""
    t = s.astype("string").str.strip()
    t = t.str.replace(r"^(R\$|US\$|\$|€)\s*", "", regex=True).str.replace(r"\s+", "", regex=True)
    nn = t.dropna()
    if len(nn) and nn.str.contains(r"^-?(?:\d{1,3}(?:\.\d{3})*|\d+),\d+$", regex=True).any():
        t = t.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    else:
        us = t.str.match(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$").fillna(False).astype(bool)
        if us.any():
            t = t.mask(us, t.str.replace(",", "", regex=False))
    out = pd.to_numeric(t.astype(object).where(t.notna(), None), errors="coerce")
    out = out.astype("float64")
    return out.replace([np.inf, -np.inf], np.nan)


def parse_datetime(s: pd.Series) -> pd.Series:
    """Converte strings em datas (dia primeiro, padrão brasileiro)."""
    t = s.astype("string").str.strip()
    nn_mask = t.notna()
    total = int(nn_mask.sum())
    best, best_ok = None, -1
    for fmt in _DATE_FORMATS:
        p = pd.to_datetime(t, format=fmt, errors="coerce")
        ok = int(p.notna().sum())
        if ok > best_ok:
            best, best_ok = p, ok
        if ok == total:
            break
    parsed = best
    missing = nn_mask & parsed.isna()
    if missing.any():
        try:
            fb = pd.to_datetime(t[missing], errors="coerce", dayfirst=True, format="mixed", utc=True)
            fb = fb.dt.tz_convert(None)
            parsed = parsed.copy()
            parsed[missing] = fb.astype(parsed.dtype)
        except (ValueError, TypeError):
            pass
    if getattr(parsed.dt, "tz", None) is not None:
        parsed = parsed.dt.tz_convert(None)
    return parsed


def parse_boolean(s: pd.Series) -> pd.Series:
    low = s.astype("string").str.strip().str.lower()

    def conv(v):
        if v is pd.NA or v is None:
            return None
        if v in TRUE_VALUES:
            return True
        if v in FALSE_VALUES:
            return False
        return None

    return low.map(conv).astype("boolean")


def infer_type(s: pd.Series) -> str:
    nn = s.dropna()
    if nn.empty:
        return "text"
    stripped = nn.astype("string").str.strip()
    if stripped.str.lower().isin(TRUE_VALUES | FALSE_VALUES).all():
        return "boolean"
    keeps_text = stripped.str.contains(r"^-?0\d", regex=True).any() or stripped.str.fullmatch(r"\d{16,}").any()
    if not keeps_text:
        num = parse_numeric(stripped)
        if num.notna().mean() >= 0.9:
            valid = num.dropna()
            if bool(((valid % 1) == 0).all()) and bool((valid.abs() < 2**53).all()):
                return "integer"
            return "float"
    if stripped.str.match(DATE_RE).mean() >= 0.8:
        if parse_datetime(stripped).notna().mean() >= 0.8:
            return "datetime"
    return "text"


def infer_types(raw: pd.DataFrame) -> dict[str, str]:
    return {c: infer_type(raw[c]) for c in raw.columns}


def build_typed_frame(raw: pd.DataFrame, types: dict[str, str]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Aplica os tipos às colunas. Retorna (DataFrame, células inválidas por coluna)."""
    out: dict[str, pd.Series] = {}
    invalid: dict[str, int] = {}
    for c in raw.columns:
        s = raw[c]
        t = types.get(c, "text")
        nn = s.notna()
        if t in ("integer", "float"):
            v = parse_numeric(s)
            if t == "integer":
                v = v.where(v.isna() | (v == v.round()))
            inv = int((nn & v.isna()).sum())
            out[c] = v.astype("Int64") if t == "integer" else v
        elif t == "datetime":
            v = parse_datetime(s)
            inv = int((nn & v.isna()).sum())
            out[c] = v
        elif t == "boolean":
            v = parse_boolean(s)
            inv = int((nn & v.isna()).sum())
            out[c] = v
        else:
            inv = 0
            out[c] = s.astype(object).where(s.notna(), np.nan)
        if inv:
            invalid[c] = inv
    return pd.DataFrame(out), invalid


def logical_type(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if pd.api.types.is_integer_dtype(s):
        return "integer"
    if pd.api.types.is_float_dtype(s):
        return "float"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    return "text"


def frame_types(df: pd.DataFrame) -> dict[str, str]:
    return {c: logical_type(df[c]) for c in df.columns}


# ------------------------------------------------------------ persistência
def write_working(df: pd.DataFrame, path) -> None:
    out = df.copy()
    for c in out.columns:
        s = out[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            valid = s.dropna()
            has_time = bool((valid.dt.normalize() != valid).any()) if len(valid) else False
            out[c] = s.dt.strftime("%Y-%m-%d %H:%M:%S" if has_time else "%Y-%m-%d")
    out.to_csv(path, index=False, encoding="utf-8")


def read_working(path, types: dict[str, str]) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8")
    raw = raw.astype("string")
    typed, _ = build_typed_frame(raw, types)
    return typed


# ---------------------------------------------------------- transformações
OPERATIONS = (
    "remove_duplicates", "fill_missing", "standardize_text", "convert_type",
    "normalize_dates", "drop_empty_columns", "filter_rows", "select_columns",
)
FILTER_OPS = ("eq", "ne", "gt", "gte", "lt", "lte", "contains", "not_contains", "in", "is_null", "not_null")


def _require_columns(df: pd.DataFrame, cols: Any) -> list[str]:
    if not isinstance(cols, (list, tuple)) or not cols:
        raise DataValidationError("Selecione ao menos uma coluna.")
    cols = list(cols)
    for c in cols:
        if c not in df.columns:
            raise DataValidationError(f"Coluna inexistente: {str(c)[:80]}")
    return cols


def _coerce_value(df: pd.DataFrame, column: str, value: Any):
    t = logical_type(df[column])
    try:
        if t in ("integer", "float"):
            if isinstance(value, str):
                value = parse_numeric(pd.Series([value])).iloc[0]
            value = float(value)
            if np.isnan(value):
                raise ValueError
            return value
        if t == "datetime":
            v = pd.to_datetime(str(value), dayfirst=True)
            if pd.isna(v):
                raise ValueError
            return v
        if t == "boolean":
            b = parse_boolean(pd.Series([str(value)])).iloc[0]
            if pd.isna(b):
                raise ValueError
            return bool(b)
    except (ValueError, TypeError):
        raise DataValidationError(f"Valor '{str(value)[:50]}' incompatível com a coluna '{column}' ({t}).")
    return str(value)


def filter_mask(df: pd.DataFrame, column: str, op: str, value: Any = None) -> pd.Series:
    if column not in df.columns:
        raise DataValidationError(f"Coluna inexistente: {str(column)[:80]}")
    if op not in FILTER_OPS:
        raise DataValidationError("Operador de filtro não permitido.")
    s = df[column]
    if op == "is_null":
        return s.isna()
    if op == "not_null":
        return s.notna()
    if value is None or (isinstance(value, str) and value == ""):
        raise DataValidationError("Informe um valor para o filtro.")
    t = logical_type(s)
    if op in ("contains", "not_contains"):
        m = s.astype("string").str.contains(str(value), case=False, regex=False).fillna(False).astype(bool)
        return m if op == "contains" else ~m
    if op == "in":
        vals = value if isinstance(value, list) else [v.strip() for v in str(value).split(",") if v.strip()]
        if not vals:
            raise DataValidationError("Informe ao menos um valor.")
        if t == "text":
            return s.isin([str(v) for v in vals])
        return s.isin([_coerce_value(df, column, v) for v in vals])
    v = _coerce_value(df, column, value)
    if t == "text" and op in ("gt", "gte", "lt", "lte"):
        raise DataValidationError("Comparações maiores/menores exigem coluna numérica ou de data.")
    cmp = {"eq": s == v, "ne": s != v, "gt": s > v, "gte": s >= v, "lt": s < v, "lte": s <= v}[op]
    return cmp.fillna(False).astype(bool)


def apply_transformation(df: pd.DataFrame, operation: str, params: dict | None) -> tuple[pd.DataFrame, str, dict]:
    """Aplica uma operação. Retorna (novo DataFrame, resumo, detalhes). Não altera o original."""
    params = params or {}
    if operation not in OPERATIONS:
        raise DataValidationError("Operação não suportada.")
    out = df.copy()
    details: dict[str, Any] = {}

    if operation == "remove_duplicates":
        subset = params.get("subset") or None
        if subset:
            subset = _require_columns(out, subset)
        before = len(out)
        out = out.drop_duplicates(subset=subset, keep="first").reset_index(drop=True)
        removed = before - len(out)
        details["removed"] = removed
        return out, f"{removed} registro(s) duplicado(s) removido(s).", details

    if operation == "fill_missing":
        cols = _require_columns(out, params.get("columns"))
        strategy = params.get("strategy")
        if strategy not in ("mean", "median", "mode", "constant", "forward_fill", "drop_rows"):
            raise DataValidationError("Estratégia de preenchimento inválida.")
        if strategy == "drop_rows":
            before = len(out)
            out = out.dropna(subset=cols).reset_index(drop=True)
            details["removed_rows"] = before - len(out)
            return out, f"{before - len(out)} registro(s) com valores ausentes removido(s).", details
        filled: dict[str, int] = {}
        for c in cols:
            miss = int(out[c].isna().sum())
            if not miss:
                continue
            t = logical_type(out[c])
            if strategy in ("mean", "median"):
                if t not in ("integer", "float"):
                    raise DataValidationError(f"A coluna '{c}' não é numérica; use moda ou valor fixo.")
                fv = out[c].astype(float).mean() if strategy == "mean" else out[c].astype(float).median()
                if t == "integer":
                    fv = int(round(fv))
            elif strategy == "mode":
                m = out[c].dropna().mode()
                if m.empty:
                    continue
                fv = m.iloc[0]
            elif strategy == "constant":
                fv = _coerce_value(out, c, params.get("value"))
                if t == "integer":
                    if float(fv) != int(fv):
                        raise DataValidationError(f"A coluna '{c}' aceita apenas inteiros.")
                    fv = int(fv)
            else:
                out[c] = out[c].ffill()
                filled[c] = miss - int(out[c].isna().sum())
                continue
            out[c] = out[c].fillna(fv)
            filled[c] = miss
        details["filled"] = filled
        return out, f"{sum(filled.values())} valor(es) ausente(s) preenchido(s) em {len(filled)} coluna(s).", details

    if operation == "standardize_text":
        mode = params.get("mode", "trim")
        if mode not in ("trim", "lower", "upper", "title"):
            raise DataValidationError("Modo de padronização inválido.")
        cols = params.get("columns") or [c for c in out.columns if logical_type(out[c]) == "text"]
        cols = _require_columns(out, cols)
        changed: dict[str, int] = {}
        for c in cols:
            if logical_type(out[c]) != "text":
                raise DataValidationError(f"A coluna '{c}' não é de texto.")
            s = out[c].astype("string")
            new = s.str.strip().str.replace(r"\s+", " ", regex=True)
            if mode == "lower":
                new = new.str.lower()
            elif mode == "upper":
                new = new.str.upper()
            elif mode == "title":
                new = new.str.title()
            diff = int(((s != new).fillna(False)).sum())
            if diff:
                out[c] = new.astype(object).where(new.notna(), np.nan)
                changed[c] = diff
        details["changed"] = changed
        return out, f"{sum(changed.values())} célula(s) padronizada(s) em {len(changed)} coluna(s).", details

    if operation in ("convert_type", "normalize_dates"):
        cols = _require_columns(out, [params.get("column")])
        c = cols[0]
        target = "datetime" if operation == "normalize_dates" else params.get("to")
        if target not in LOGICAL_TYPES:
            raise DataValidationError("Tipo de destino inválido.")
        s = out[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            raw = s.dt.strftime("%Y-%m-%d %H:%M:%S").astype("string")
        else:
            raw = s.astype("string")
        raw = raw.replace(r"^\s*$", pd.NA, regex=True)
        typed, invalid = build_typed_frame(pd.DataFrame({c: raw}), {c: target})
        out[c] = typed[c]
        if operation == "normalize_dates":
            out[c] = out[c].dt.normalize()
        bad = invalid.get(c, 0)
        details["converted_to_missing"] = bad
        msg = f"Coluna '{c}' convertida para {target}."
        if bad:
            msg += f" {bad} valor(es) não convertido(s) passaram a ausentes."
        return out, msg, details

    if operation == "drop_empty_columns":
        empty = [c for c in out.columns if out[c].isna().all()]
        out = out.drop(columns=empty)
        details["dropped"] = empty
        return out, f"{len(empty)} coluna(s) vazia(s) removida(s).", details

    if operation == "filter_rows":
        c = params.get("column")
        mask = filter_mask(out, c, params.get("operator"), params.get("value"))
        before = len(out)
        out = out[mask].reset_index(drop=True)
        details["removed_rows"] = before - len(out)
        return out, f"Filtro aplicado: {len(out)} registro(s) mantido(s), {before - len(out)} removido(s).", details

    cols = _require_columns(out, params.get("columns"))
    if len(set(cols)) != len(cols):
        raise DataValidationError("Colunas duplicadas na seleção.")
    dropped = [c for c in out.columns if c not in cols]
    out = out[cols]
    details["dropped"] = dropped
    return out, f"{len(cols)} coluna(s) mantida(s), {len(dropped)} removida(s).", details
