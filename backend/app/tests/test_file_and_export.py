import io
import zipfile

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook

from app.services.data_quality_service import build_quality_report
from app.services.file_service import FileProcessingError, clean_column_names, file_format, read_raw, validate_file_content
from app.services.report_service import (build_report_content, dataframe_to_csv, dataframe_to_xlsx, report_to_csv,
                                         report_to_xlsx, sanitize_cell)
from app.tests.helpers import SALES_COLS, SALES_ROWS, sales_typed


def write_csv(tmp_path, text, name="a.csv", enc="utf-8"):
    p = tmp_path / name
    p.write_bytes(text.encode(enc))
    return p


def test_extension_whitelist():
    assert file_format("dados.CSV") == "csv" and file_format("a.xlsx") == "xlsx"
    for bad in ("virus.exe", "a.xlsm", "a.xls", "a.csv.php", "semextensao"):
        with pytest.raises(FileProcessingError):
            file_format(bad)


def test_csv_semicolon_and_latin1(tmp_path):
    p = write_csv(tmp_path, "Produto;Preço\nCafé;1,50\nPão;2,00\n", enc="latin-1")
    validate_file_content(p, "csv")
    df, notes = read_raw(p, "csv")
    assert list(df.columns) == ["Produto", "Preço"] and df["Produto"].iloc[0] == "Café" and notes == []


def test_csv_rejects_binary_empty_and_ragged(tmp_path):
    exe = tmp_path / "x.csv"
    exe.write_bytes(b"MZ\x90\x00\x03" + b"\x00" * 100)
    with pytest.raises(FileProcessingError):
        validate_file_content(exe, "csv")
    empty = tmp_path / "e.csv"
    empty.write_bytes(b"")
    with pytest.raises(FileProcessingError):
        validate_file_content(empty, "csv")
    ragged = write_csv(tmp_path, "a,b\n1,2\n1,2,3,4\n", "r.csv")
    with pytest.raises(FileProcessingError):
        read_raw(ragged, "csv")
    header_only = write_csv(tmp_path, "a,b\n", "h.csv")
    with pytest.raises(FileProcessingError):
        read_raw(header_only, "csv")


def test_row_limit_enforced(tmp_path):
    p = write_csv(tmp_path, "a\n" + "\n".join(str(i) for i in range(50)))
    with pytest.raises(FileProcessingError):
        read_raw(p, "csv", max_rows=10)
    assert len(read_raw(p, "csv", max_rows=50)[0]) == 50


def test_header_cleanup():
    names, notes = clean_column_names(["a", "a", None, " b  c "])
    assert names == ["a", "a_2", "coluna_3", "b c"] and len(notes) == 2


def test_xlsx_roundtrip_and_validation(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.append(SALES_COLS)
    ws.append(["Caneta", "Papelaria", 2.5, 10, pd.Timestamp("2024-01-05").to_pydatetime()])
    ws.append(["Mouse", "Informática", 49.9, 3, pd.Timestamp("2024-02-10").to_pydatetime()])
    p = tmp_path / "v.xlsx"
    wb.save(p)
    validate_file_content(p, "xlsx")
    df, _ = read_raw(p, "xlsx")
    assert df.shape == (2, 5) and df["Quantidade"].iloc[0] == "10" and df["Data"].iloc[0] == "2024-01-05"
    fake = tmp_path / "f.xlsx"
    fake.write_bytes(b"not a zip")
    with pytest.raises(FileProcessingError):
        validate_file_content(fake, "xlsx")
    notxl = tmp_path / "z.xlsx"
    with zipfile.ZipFile(notxl, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(FileProcessingError):
        validate_file_content(notxl, "xlsx")


def test_sanitize_cell_blocks_formulas_but_not_numbers():
    assert sanitize_cell("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
    assert sanitize_cell("+1+1") == "'+1+1" and sanitize_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_cell("-2+3") == "'-2+3"
    assert sanitize_cell(-5) == -5 and sanitize_cell("normal") == "normal"


def test_dataset_exports_neutralize_formulas():
    rows = SALES_ROWS + [["=cmd|' /C calc'!A0", "Papelaria", "1,00", "1", "01/04/2024"]]
    from app.tests.helpers import sales_typed as st
    df, _, _ = st(rows)
    csv_text = dataframe_to_csv(df).decode("utf-8-sig")
    assert "'=cmd" in csv_text and "\n=cmd" not in csv_text
    wb = load_workbook(io.BytesIO(dataframe_to_xlsx(df)))
    vals = [c.value for r in wb["Dados"].iter_rows() for c in r]
    assert "'=cmd|' /C calc'!A0" in vals and "=cmd|' /C calc'!A0" not in vals
    assert wb["Dados"].max_row == len(df) + 1


def test_report_content_and_exports():
    df, types, _ = sales_typed()
    q = build_quality_report(df)
    content = build_report_content("Relatório de vendas", {"name": "Vendas", "original_filename": "v.csv"}, df, types, q,
                                   [{"operation": "import", "summary": "Importado", "created_at": "2024-01-01"}],
                                   [{"question": "=1+1", "answer": "Resposta", "mode": "deterministic"}])
    labels = {i["label"]: i["value"] for i in content["indicators"]}
    assert labels["Registros"] == 8 and labels["Faturamento total"] == pytest.approx(2.5 * 30 + 15.9 * 10 + 49.9 * 8 + 89 * 3)
    assert content["charts"] and all(c["data"] for c in content["charts"])
    csv_bytes = report_to_csv(content).decode("utf-8-sig")
    assert "Indicadores" in csv_bytes and "'=1+1" in csv_bytes
    wb = load_workbook(io.BytesIO(report_to_xlsx(content)))
    assert {"Resumo", "Estatísticas", "Qualidade", "Transformações", "Consultas", "Gráficos"} <= set(wb.sheetnames)
    assert wb["Consultas"]["A2"].value == "'=1+1"
