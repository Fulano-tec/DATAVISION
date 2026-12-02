import pandas as pd

from app.services.data_processing_service import apply_transformation, infer_types, normalize_raw, build_typed_frame
from app.services.data_quality_service import build_quality_report
from app.tests.helpers import SALES_COLS, SALES_ROWS, sales_typed


def test_clean_dataset_scores_high():
    df, _, _ = sales_typed()
    q = build_quality_report(df)
    assert q["duplicate_rows"] == 0 and q["missing_cells"] == 0 and q["score"] >= 95
    # a quantidade 20 é atípica pelo critério 1,5×IQR; é o único apontamento esperado
    assert [i["type"] for i in q["issues"]] == ["outliers"]


def test_perfect_dataset_scores_100():
    df = pd.DataFrame({"a": [1, 2, 3, 4], "b": ["x", "y", "z", "w"]})
    assert build_quality_report(df)["score"] == 100.0


def test_detects_problems():
    rows = SALES_ROWS + [SALES_ROWS[0], ["papelaria x", "papelaria", "", "7", "99/99/2024"], ["  Mouse ", "Informática", "49,90", "abc", "01/04/2024"]]
    raw = normalize_raw(pd.DataFrame(rows, columns=SALES_COLS))
    types = infer_types(raw)
    df, invalid = build_typed_frame(raw, types)
    q = build_quality_report(df, invalid)
    kinds = {i["type"] for i in q["issues"]}
    assert q["duplicate_rows"] == 1
    assert {"duplicates", "missing_values", "text_format"} <= kinds
    assert q["missing_cells"] >= 2 and q["score"] < 100
    assert "Preço" in q["affected_columns"]


def test_outliers_and_case_variants():
    df = pd.DataFrame({"v": pd.array([10, 11, 12, 10, 11, 12, 10, 11, 5000], dtype="Int64"),
                       "uf": ["sp", "SP", "SP", "rj", "RJ", "RJ", "RJ", "SP", "SP"]})
    q = build_quality_report(df)
    kinds = {i["type"] for i in q["issues"]}
    assert "outliers" in kinds and "case_variants" in kinds


def test_empty_column_and_suggestion_fixes_it():
    df = pd.DataFrame({"a": [1, 2, 2], "b": [None, None, None]})
    q = build_quality_report(df)
    issue = next(i for i in q["issues"] if i["type"] == "empty_column")
    out, _, _ = apply_transformation(df, issue["suggestion"]["operation"], issue["suggestion"]["params"])
    assert "b" not in out.columns
    dup = next(i for i in q["issues"] if i["type"] == "duplicates") if q["duplicate_rows"] else None
    assert dup is None or dup["count"] >= 1
