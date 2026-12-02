import tempfile
from pathlib import Path

import pandas as pd
import pytest

from app.services.data_processing_service import (
    DataValidationError, apply_transformation, build_typed_frame, frame_types, infer_types,
    normalize_raw, parse_numeric, read_working, write_working,
)
from app.tests.helpers import sales_raw, sales_typed


def test_infer_types_sales():
    types = infer_types(sales_raw())
    assert types == {"Produto": "text", "Categoria": "text", "Preço": "float", "Quantidade": "integer", "Data": "datetime"}


def test_parse_numeric_formats():
    s = pd.Series(["R$ 1.234,56", "1,5", "12.5", "-3", None, "abc"], dtype="string")
    out = parse_numeric(s)
    assert out.iloc[0] == 1234.56 and out.iloc[1] == 1.5
    assert pd.isna(out.iloc[4]) and pd.isna(out.iloc[5])
    us = parse_numeric(pd.Series(["1,234.50", "10.25"], dtype="string"))
    assert us.iloc[0] == 1234.5 and us.iloc[1] == 10.25


def test_leading_zeros_stay_text():
    raw = normalize_raw(pd.DataFrame({"cep": ["01310100", "02020000", "00500000"], "n": ["1", "2", "3"]}))
    assert infer_types(raw) == {"cep": "text", "n": "integer"}


def test_boolean_and_invalid_counts():
    raw = normalize_raw(pd.DataFrame({"ativo": ["sim", "não", "sim"], "v": ["1", "2", "x"] }))
    assert infer_types(raw)["ativo"] == "boolean"
    df, invalid = build_typed_frame(raw, {"ativo": "boolean", "v": "integer"})
    assert invalid == {"v": 1} and df["v"].isna().sum() == 1


def test_blank_cells_become_missing():
    raw = normalize_raw(pd.DataFrame({"a": ["x", "  ", "", "y"]}))
    assert raw["a"].isna().sum() == 2


def test_working_roundtrip():
    df, types, _ = sales_typed()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "w.csv"
        write_working(df, p)
        back = read_working(p, types)
    assert frame_types(back) == frame_types(df)
    assert back["Preço"].sum() == pytest.approx(df["Preço"].sum())
    assert back["Data"].min() == df["Data"].min()


def test_remove_duplicates_keeps_original_untouched():
    df, _, _ = sales_typed()
    dup = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    out, summary, details = apply_transformation(dup, "remove_duplicates", {})
    assert details["removed"] == 1 and len(out) == len(df) and len(dup) == len(df) + 1


def test_fill_missing_median_and_errors():
    df = pd.DataFrame({"v": pd.array([1.0, None, 3.0, 10.0]), "t": ["a", None, "b", "b"]})
    out, _, d = apply_transformation(df, "fill_missing", {"columns": ["v"], "strategy": "median"})
    assert out["v"].iloc[1] == 3.0 and d["filled"] == {"v": 1}
    with pytest.raises(DataValidationError):
        apply_transformation(df, "fill_missing", {"columns": ["t"], "strategy": "mean"})
    out, _, _ = apply_transformation(df, "fill_missing", {"columns": ["t"], "strategy": "mode"})
    assert out["t"].iloc[1] == "b"
    out, _, _ = apply_transformation(df, "fill_missing", {"columns": ["v"], "strategy": "drop_rows"})
    assert len(out) == 3


def test_standardize_text_modes():
    df = pd.DataFrame({"c": ["  sp ", "SP", "Rj  ", None]})
    out, _, d = apply_transformation(df, "standardize_text", {"columns": ["c"], "mode": "upper"})
    assert list(out["c"].dropna()) == ["SP", "SP", "RJ"] and d["changed"]["c"] == 2


def test_convert_type_reports_invalid():
    df = pd.DataFrame({"x": ["1", "2", "abc"]})
    out, msg, d = apply_transformation(df, "convert_type", {"column": "x", "to": "integer"})
    assert d["converted_to_missing"] == 1 and out["x"].isna().sum() == 1 and "não convertido" in msg


def test_normalize_dates_drops_time():
    df = pd.DataFrame({"d": pd.to_datetime(["2024-01-01 10:30:00", "2024-01-02 23:59:00"])})
    out, _, _ = apply_transformation(df, "normalize_dates", {"column": "d"})
    assert (out["d"].dt.hour == 0).all()


def test_filter_and_select():
    df, _, _ = sales_typed()
    out, _, _ = apply_transformation(df, "filter_rows", {"column": "Preço", "operator": "gt", "value": "20"})
    assert set(out["Produto"]) == {"Mouse", "Teclado"}
    out, _, _ = apply_transformation(df, "filter_rows", {"column": "Data", "operator": "gte", "value": "01/03/2024"})
    assert len(out) == 4
    out, _, _ = apply_transformation(df, "select_columns", {"columns": ["Produto", "Preço"]})
    assert list(out.columns) == ["Produto", "Preço"]
    with pytest.raises(DataValidationError):
        apply_transformation(df, "filter_rows", {"column": "Inexistente", "operator": "eq", "value": "1"})
    with pytest.raises(DataValidationError):
        apply_transformation(df, "filter_rows", {"column": "Produto", "operator": "gt", "value": "1"})
    with pytest.raises(DataValidationError):
        apply_transformation(df, "drop_database", {})


def test_drop_empty_columns():
    df = pd.DataFrame({"a": [1, 2], "b": [None, None]})
    out, _, d = apply_transformation(df, "drop_empty_columns", {})
    assert list(out.columns) == ["a"] and d["dropped"] == ["b"]
