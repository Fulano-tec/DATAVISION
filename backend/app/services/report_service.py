"""Montagem e exportação de relatórios (CSV/XLSX) com proteção contra injeção de fórmulas."""
from __future__ import annotations

import csv
import datetime as dt
import io

import pandas as pd

from app.services import analytics_service as an
from app.utils.formatting import fmt_number
from app.utils.serialization import to_native

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_cell(v):
    """Neutraliza fórmulas: textos iniciados por = + - @ recebem um apóstrofo. Números não são alterados."""
    if isinstance(v, str) and v.startswith(FORMULA_PREFIXES):
        return "'" + v
    return v


def _plain(v):
    v = to_native(v)
    if isinstance(v, (dict, list)):
        return str(v)
    return v


# ---------------------------------------------------------------- relatório
def build_report_content(title: str, dataset: dict, df: pd.DataFrame, types: dict, quality: dict,
                         transformations: list[dict], queries: list[dict]) -> dict:
    stats = an.describe_dataset(df, types)["columns"]
    indicators = [
        {"label": "Registros", "value": quality["total_rows"]},
        {"label": "Colunas", "value": quality["total_columns"]},
        {"label": "Pontuação de qualidade", "value": quality["score"]},
        {"label": "Registros duplicados", "value": quality["duplicate_rows"]},
        {"label": "Valores ausentes", "value": quality["missing_cells"]},
        {"label": "Inconsistências", "value": quality["inconsistent_cells"]},
    ]
    k = an.classify(df, types)
    rv, rv2 = an.revenue_spec(k["measures"])
    if rv and not df.empty:
        total = an.value_series(df, types, rv, rv2).sum()
        indicators.append({"label": "Faturamento total" if rv2 or "fatur" in rv.lower() else f"Soma de {rv}", "value": float(total)})
    return to_native({
        "title": title, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "dataset": dataset,
        "indicators": indicators, "statistics": stats,
        "quality": {k_: quality[k_] for k_ in ("score", "duplicate_rows", "missing_cells", "inconsistent_cells",
                                                "affected_columns", "issues")},
        "transformations": transformations, "queries": queries, "charts": an.auto_charts(df, types, 4),
    })


def _flat_rows(content: dict) -> list[list]:
    rows: list[list] = [["Seção", "Item", "Valor"]]
    ds = content["dataset"]
    rows.append(["Conjunto de dados", "Nome", ds.get("name")])
    rows.append(["Conjunto de dados", "Arquivo original", ds.get("original_filename")])
    rows.append(["Conjunto de dados", "Data da análise", content["generated_at"]])
    for i in content["indicators"]:
        rows.append(["Indicadores", i["label"], i["value"]])
    for s in content["statistics"]:
        for k in ("count", "missing", "sum", "mean", "median", "min", "max", "unique", "mode"):
            if s.get(k) is not None:
                rows.append(["Estatísticas · " + s["column"], k, s[k]])
    for i in content["quality"]["issues"]:
        rows.append(["Problemas encontrados", i.get("column") or "(geral)", i["message"]])
    for t in content["transformations"]:
        rows.append(["Transformações", t.get("operation"), t.get("summary")])
    for q in content["queries"]:
        rows.append(["Consultas", q.get("question"), q.get("answer")])
    for c in content["charts"]:
        for p in c["data"]:
            rows.append(["Gráfico · " + c["title"], p["label"], p["value"]])
    return [[_plain(sanitize_cell(_plain(c))) for c in r] for r in rows]


def report_to_csv(content: dict) -> bytes:
    buf = io.StringIO()
    csv.writer(buf).writerows(_flat_rows(content))
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def report_to_xlsx(content: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, Reference
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    ds = content["dataset"]
    ws.append(["Relatório", sanitize_cell(content["title"])])
    ws.append(["Conjunto de dados", sanitize_cell(ds.get("name"))])
    ws.append(["Data da análise", content["generated_at"]])
    ws.append([])
    ws.append(["Indicador", "Valor"])
    for i in content["indicators"]:
        ws.append([sanitize_cell(i["label"]), _plain(i["value"])])
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 24
    for c in ws[5]:
        c.font = Font(bold=True)

    st = wb.create_sheet("Estatísticas")
    keys = ["column", "dtype", "count", "missing", "sum", "mean", "median", "min", "max", "unique"]
    st.append(["Coluna", "Tipo", "Preenchidos", "Ausentes", "Soma", "Média", "Mediana", "Mínimo", "Máximo", "Distintos"])
    for s in content["statistics"]:
        st.append([_plain(sanitize_cell(_plain(s.get(k)))) for k in keys])

    q = wb.create_sheet("Qualidade")
    q.append(["Gravidade", "Coluna", "Quantidade", "Descrição"])
    for i in content["quality"]["issues"]:
        q.append([i["severity"], sanitize_cell(i.get("column") or ""), i["count"], sanitize_cell(i["message"])])

    t = wb.create_sheet("Transformações")
    t.append(["Operação", "Resumo", "Data"])
    for x in content["transformations"]:
        t.append([sanitize_cell(x.get("operation")), sanitize_cell(x.get("summary")), x.get("created_at")])

    cq = wb.create_sheet("Consultas")
    cq.append(["Pergunta", "Resposta", "Modo"])
    for x in content["queries"]:
        cq.append([sanitize_cell(x.get("question")), sanitize_cell(x.get("answer")), x.get("mode")])

    g = wb.create_sheet("Gráficos")
    row = 1
    for c in content["charts"]:
        g.cell(row=row, column=1, value=sanitize_cell(c["title"])).font = Font(bold=True)
        top = row + 1
        g.cell(row=top, column=1, value="Categoria")
        g.cell(row=top, column=2, value="Valor")
        for n, p in enumerate(c["data"], start=1):
            g.cell(row=top + n, column=1, value=sanitize_cell(str(p["label"])))
            g.cell(row=top + n, column=2, value=_plain(p["value"]))
        last = top + len(c["data"])
        ch = LineChart() if c["kind"] == "line" else BarChart()
        ch.title = str(c["title"])[:60]
        ch.add_data(Reference(g, min_col=2, min_row=top, max_row=last), titles_from_data=True)
        ch.set_categories(Reference(g, min_col=1, min_row=top + 1, max_row=last))
        ch.height, ch.width = 7.5, 16
        g.add_chart(ch, f"D{row}")
        row = max(last, row + 16) + 2
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


# ----------------------------------------------------- exportação de dados
def _export_frame(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d %H:%M:%S").where(out[c].notna(), None)
    return out


def dataframe_to_csv(df: pd.DataFrame) -> bytes:
    out = _export_frame(df)
    for c in out.columns:
        if not (pd.api.types.is_numeric_dtype(out[c]) or pd.api.types.is_bool_dtype(out[c])):
            out[c] = out[c].map(lambda v: sanitize_cell(v) if isinstance(v, str) else v)
    out.columns = [sanitize_cell(str(c)) for c in out.columns]
    return out.to_csv(index=False).encode("utf-8-sig")


def dataframe_to_xlsx(df: pd.DataFrame) -> bytes:
    from openpyxl import Workbook
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Dados")
    out = _export_frame(df)
    ws.append([sanitize_cell(str(c)) for c in out.columns])
    for row in out.itertuples(index=False, name=None):
        ws.append([_plain(sanitize_cell(None if v is pd.NA or (isinstance(v, float) and v != v) else
                                        (bool(v) if isinstance(v, bool) else v))) for v in row])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
