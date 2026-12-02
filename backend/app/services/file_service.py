"""Validação e leitura segura de arquivos CSV/XLSX (módulo puro; limites vêm por parâmetro)."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import re
import zipfile
from pathlib import Path

import pandas as pd

ALLOWED_EXTENSIONS = {".csv": "csv", ".xlsx": "xlsx"}
MAX_UNCOMPRESSED_XLSX = 300 * 1024 * 1024


class FileProcessingError(ValueError):
    """Arquivo inválido ou fora dos limites (mensagem segura para o usuário)."""


class FileTooLargeError(FileProcessingError):
    """Upload maior que o limite configurado."""


def file_format(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise FileProcessingError("Formato não suportado. Envie um arquivo .csv ou .xlsx.")
    return ALLOWED_EXTENSIONS[ext]


def safe_display_name(filename: str) -> str:
    """Nome apenas para exibição (nunca usado como caminho)."""
    name = Path((filename or "arquivo").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f]", "", name)
    return name[:200] or "arquivo"


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_file_content(path, fmt: str) -> None:
    """Confere o conteúdo real (assinatura), não apenas a extensão."""
    p = Path(path)
    if p.stat().st_size == 0:
        raise FileProcessingError("O arquivo está vazio.")
    with open(p, "rb") as f:
        head = f.read(8192)
    if fmt == "xlsx":
        if not head.startswith(b"PK\x03\x04"):
            raise FileProcessingError("O arquivo não é um XLSX válido.")
        try:
            with zipfile.ZipFile(p) as z:
                names = z.namelist()
                if "xl/workbook.xml" not in names:
                    raise FileProcessingError("O arquivo não é uma planilha Excel (.xlsx) válida.")
                if any(n.lower().endswith("vbaproject.bin") for n in names):
                    raise FileProcessingError("Planilhas com macros não são aceitas.")
                if sum(i.file_size for i in z.infolist()) > MAX_UNCOMPRESSED_XLSX:
                    raise FileProcessingError("O conteúdo descompactado da planilha excede o limite permitido.")
        except zipfile.BadZipFile as e:
            raise FileProcessingError("O arquivo XLSX está corrompido.") from e
    else:
        if b"\x00" in head or head.startswith((b"MZ", b"\x7fELF", b"%PDF", b"PK\x03\x04")):
            raise FileProcessingError("O arquivo não parece ser um CSV de texto válido.")


def clean_column_names(names) -> tuple[list[str], list[str]]:
    """Normaliza cabeçalhos: vazios → coluna_N, duplicados → sufixo _2. Retorna (nomes, avisos)."""
    out, notes, seen = [], [], {}
    for i, n in enumerate(names, 1):
        name = "" if n is None or (isinstance(n, float) and pd.isna(n)) else re.sub(r"\s+", " ", str(n)).strip()
        if not name:
            name = f"coluna_{i}"
            notes.append(f"Cabeçalho vazio na posição {i} renomeado para '{name}'.")
        base, k = name, seen.get(name, 0)
        if k:
            while f"{base}_{k + 1}" in seen:
                k += 1
            name = f"{base}_{k + 1}"
            notes.append(f"Cabeçalho duplicado '{base}' renomeado para '{name}'.")
        seen[base] = seen.get(base, 0) + 1
        seen[name] = seen.get(name, 0) + (0 if name == base else 1)
        out.append(name[:120])
    return out, notes


def _read_csv(path: Path, max_rows: int) -> pd.DataFrame:
    sample = None
    enc = None
    for e in ("utf-8-sig", "latin-1"):
        try:
            with open(path, "r", encoding=e) as f:
                sample = f.read(16384)
            enc = e
            break
        except UnicodeDecodeError:
            continue
    if enc is None or sample is None:
        raise FileProcessingError("Não foi possível ler a codificação do arquivo.")
    try:
        sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ","
    try:
        df = pd.read_csv(path, sep=sep, dtype=str, encoding=enc, nrows=max_rows + 1,
                         on_bad_lines="error", keep_default_na=False, na_values=[""])
    except pd.errors.EmptyDataError as e:
        raise FileProcessingError("O arquivo está vazio ou sem cabeçalho.") from e
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as e:
        raise FileProcessingError("O CSV está mal formatado (número de colunas inconsistente ou conteúdo inválido).") from e
    return df


def _cell(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat(sep=" ") if isinstance(v, dt.datetime) and (v.hour or v.minute or v.second) else v.strftime("%Y-%m-%d")
    return str(v)


def _read_xlsx(path: Path, max_rows: int, max_cols: int) -> pd.DataFrame:
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise FileProcessingError("Não foi possível abrir a planilha XLSX.") from e
    try:
        ws = wb.worksheets[0]
        rows = ws.iter_rows(values_only=True, max_col=max_cols + 1)
        header = None
        data = []
        for row in rows:
            if header is None:
                if row and any(c is not None and str(c).strip() for c in row):
                    header = list(row)
                continue
            if row and any(c is not None and str(c).strip() for c in row):
                data.append([_cell(c) for c in row])
                if len(data) > max_rows:
                    break
    finally:
        wb.close()
    if header is None:
        raise FileProcessingError("A planilha está vazia.")
    while header and header[-1] is None:
        header.pop()
    if not header:
        raise FileProcessingError("Não foi encontrado cabeçalho na planilha.")
    n = len(header)
    data = [(r + [None] * n)[:n] for r in data]
    return pd.DataFrame(data, columns=[str(h) if h is not None else "" for h in header], dtype="object")


def read_raw(path, fmt: str, max_rows: int = 200_000, max_cols: int = 200) -> tuple[pd.DataFrame, list[str]]:
    """Lê o arquivo como strings. Retorna (DataFrame bruto, avisos de cabeçalho)."""
    path = Path(path)
    df = _read_csv(path, max_rows) if fmt == "csv" else _read_xlsx(path, max_rows, max_cols)
    if df.shape[1] == 0:
        raise FileProcessingError("Nenhuma coluna encontrada no arquivo.")
    if df.shape[1] > max_cols:
        raise FileProcessingError(f"O arquivo possui mais de {max_cols} colunas (limite configurado).")
    if len(df) > max_rows:
        raise FileProcessingError(f"O arquivo excede o limite de {max_rows:,} registros.".replace(",", "."))
    if len(df) == 0:
        raise FileProcessingError("O arquivo possui cabeçalho, mas nenhum registro.")
    names, notes = clean_column_names(list(df.columns))
    df.columns = names
    df = df.astype("string")
    return df, notes
