"""Dados sintéticos para testes (nenhum dado pessoal real)."""
import pandas as pd

from app.services.data_processing_service import build_typed_frame, infer_types, normalize_raw

SALES_ROWS = [
    ["Caneta", "Papelaria", "2,50", "10", "05/01/2024"],
    ["Caderno", "Papelaria", "15,90", "4", "20/01/2024"],
    ["Mouse", "Informática", "49,90", "3", "10/02/2024"],
    ["Teclado", "Informática", "89,00", "2", "15/02/2024"],
    ["Caneta", "Papelaria", "2,50", "20", "03/03/2024"],
    ["Mouse", "Informática", "49,90", "5", "28/03/2024"],
    ["Caderno", "Papelaria", "15,90", "6", "12/03/2024"],
    ["Teclado", "Informática", "89,00", "1", "30/03/2024"],
]
SALES_COLS = ["Produto", "Categoria", "Preço", "Quantidade", "Data"]


def sales_raw(rows=None) -> pd.DataFrame:
    return normalize_raw(pd.DataFrame(rows or SALES_ROWS, columns=SALES_COLS))


def sales_typed(rows=None):
    raw = sales_raw(rows)
    types = infer_types(raw)
    df, invalid = build_typed_frame(raw, types)
    return df, types, invalid
