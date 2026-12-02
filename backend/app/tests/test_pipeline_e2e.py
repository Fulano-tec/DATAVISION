"""Fluxo completo do núcleo (sem web/banco): arquivo sujo → qualidade → limpeza → análise → pergunta → exportação."""
import io
import tempfile
from pathlib import Path

from openpyxl import load_workbook

from app.services.ai_service import AIConfig, answer_question
from app.services.analytics_service import auto_charts
from app.services.data_processing_service import (apply_transformation, build_typed_frame, infer_types, normalize_raw,
                                                  frame_types, read_working, write_working)
from app.services.data_quality_service import build_quality_report
from app.services.file_service import read_raw
from app.services.report_service import build_report_content, dataframe_to_xlsx

MESSY = (
    "Produto;Categoria;Preço;Quantidade;Data;Obs;Vazia\n"
    "Caneta ;papelaria;R$ 2,50;10;05/01/2024;ok;\n"
    "Caneta;Papelaria;R$ 2,50;10;05/01/2024;ok;\n"
    "Caderno;Papelaria;R$ 15,90;4;20/01/2024;;\n"
    "Mouse;INFORMÁTICA;R$ 1.249,90;3;10/02/2024;novo;\n"
    "Teclado;Informática;;2;31/02/2024;;\n"
    "Mouse;Informática;R$ 1.249,90;5;28/03/2024;;\n"
    "Monitor;Informática;R$ 899,00;x;15/03/2024;;\n"
    "Caneta;Papelaria;R$ 2,50;20;03/03/2024;;\n"
).encode("utf-8")


def test_messy_file_end_to_end():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sujo.csv"
        path.write_bytes(MESSY)
        raw, notes = read_raw(path, "csv")
        raw = normalize_raw(raw)
        types = infer_types(raw)
        assert types["Preço"] == "float" and types["Data"] == "datetime"
        # 7 de 8 valores numéricos (87,5%) < limiar de 90%: inferido como texto; o usuário corrige na revisão da importação
        assert types["Quantidade"] == "text"
        types["Quantidade"] = "integer"
        df, invalid = build_typed_frame(raw, types)
        assert df["Preço"].max() == 1249.9                      # "R$ 1.249,90" lido corretamente
        assert invalid == {"Quantidade": 1, "Data": 1}          # "x" e 31/02 são reportados, não escondidos

        q = build_quality_report(df, invalid)
        assert "Vazia" in q["empty_columns"] and q["inconsistent_cells"] > 0 and q["score"] < 100
        kinds = {i["type"] for i in q["issues"]}
        assert {"empty_column", "missing_values", "invalid_type"} <= kinds

        # aplica as correções sugeridas pelo próprio relatório de qualidade
        for issue in q["issues"]:
            s = issue.get("suggestion")
            if s and s["operation"] in ("drop_empty_columns", "standardize_text", "remove_duplicates"):
                df, _, _ = apply_transformation(df, s["operation"], s["params"])
        df, _, _ = apply_transformation(df, "standardize_text", {"columns": ["Produto", "Categoria"], "mode": "title"})
        # "Caneta " e "papelaria" só ficam idênticos após padronizar: a ordem das operações importa
        assert build_quality_report(df)["duplicate_rows"] == 1
        df, _, _ = apply_transformation(df, "remove_duplicates", {})
        q2 = build_quality_report(df)
        assert "Vazia" not in df.columns and q2["duplicate_rows"] == 0
        assert set(df["Categoria"].dropna()) == {"Papelaria", "Informática"}
        assert q2["score"] > q["score"]

        # persistência e recarga preservam tipos e valores
        write_working(df, Path(d) / "w.csv")
        back = read_working(Path(d) / "w.csv", frame_types(df))
        assert len(back) == len(df) and back["Preço"].sum() == df["Preço"].sum()

        types2 = frame_types(back)
        r = answer_question(back, types2, "Qual categoria possui maior quantidade de vendas?", q2, AIConfig(), "deterministic")
        assert r["status"] == "ok" and r["result"]["data"]["data"][0]["label"] == "Papelaria"
        assert auto_charts(back, types2)

        content = build_report_content("T", {"name": "n", "original_filename": "sujo.csv"}, back, types2, q2, [], [])
        assert content["indicators"][0]["value"] == len(back)
        wb = load_workbook(io.BytesIO(dataframe_to_xlsx(back)))
        assert wb["Dados"].max_row == len(back) + 1
