"""Orquestra banco de dados + armazenamento em disco + núcleo de processamento.

Layout em disco (somente UUIDs nos caminhos; nomes enviados pelo usuário nunca viram caminho):
  STORAGE_DIR/<user_id>/<dataset_id>/original.<ext>   arquivo original, imutável
  STORAGE_DIR/<user_id>/<dataset_id>/working.csv      cópia de trabalho (após transformações)
"""
from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

import pandas as pd
from fastapi import HTTPException, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Dataset, DatasetColumn, ImportedFile, QualityReport, Transformation, User
from app.services.data_processing_service import (
    DataValidationError, apply_transformation, build_typed_frame, frame_types, infer_types, normalize_raw, read_working,
    write_working,
)
from app.services.data_quality_service import build_quality_report
from app.services.file_service import (
    FileProcessingError, FileTooLargeError, file_format, read_raw, safe_display_name, sha256_file, validate_file_content,
)
from app.utils.audit import record_event
from app.utils.serialization import to_native


# ----------------------------------------------------------------- caminhos
def dataset_dir(ds: Dataset) -> Path:
    base = settings.storage_path
    p = (base / str(ds.user_id) / str(ds.id)).resolve()
    if base not in p.parents:
        raise RuntimeError("Caminho de armazenamento inválido.")
    return p


def original_path(ds: Dataset) -> Path:
    return dataset_dir(ds) / f"original.{ds.file_format}"


def working_path(ds: Dataset) -> Path:
    return dataset_dir(ds) / "working.csv"


# --------------------------------------------------------------- utilitários
def preview_payload(df: pd.DataFrame, dtypes: dict[str, str], offset: int, limit: int) -> dict:
    chunk = df.iloc[offset: offset + limit]
    rows = [[to_native(v) for v in row] for row in chunk.itertuples(index=False, name=None)]
    return {"columns": [{"name": c, "dtype": dtypes.get(c, "text")} for c in df.columns],
            "rows": rows, "total_rows": len(df), "offset": offset, "limit": limit}


def _replace_columns(db: Session, ds: Dataset, df: pd.DataFrame, types: dict[str, str], invalid: dict[str, int]) -> None:
    db.execute(delete(DatasetColumn).where(DatasetColumn.dataset_id == ds.id))
    for i, c in enumerate(df.columns):
        db.add(DatasetColumn(dataset_id=ds.id, position=i, name=c, dtype=types.get(c, "text"),
                             null_count=int(df[c].isna().sum()), unique_count=int(df[c].nunique()),
                             invalid_count=int(invalid.get(c, 0))))
    db.flush()
    db.expire(ds, ["columns"])


def _types_of(ds: Dataset) -> dict[str, str]:
    return {c.name: c.dtype for c in ds.columns}


def load_frame(ds: Dataset) -> tuple[pd.DataFrame, dict[str, str]]:
    if ds.status != "ready":
        raise HTTPException(409, "Confirme a importação deste conjunto antes de analisá-lo.")
    path = working_path(ds)
    if not path.exists():
        raise HTTPException(404, "Os dados deste conjunto não foram encontrados no armazenamento.")
    types = _types_of(ds)
    return read_working(path, types), types


def load_pending_preview(ds: Dataset, offset: int, limit: int) -> dict:
    try:
        raw, _ = read_raw(original_path(ds), ds.file_format, settings.max_rows, settings.max_columns)
    except FileProcessingError as e:
        raise HTTPException(400, str(e))
    return preview_payload(raw, _types_of(ds), offset, limit)


# ------------------------------------------------------------------ upload
def create_pending_dataset(db: Session, user: User, upload: UploadFile, name: str | None, ip: str | None):
    display = safe_display_name(upload.filename or "")

    def fail(msg: str, size: int = 0, fmt: str | None = None, code: int = 400):
        db.add(ImportedFile(user_id=user.id, dataset_id=None, original_filename=display, file_format=fmt,
                            size_bytes=size, status="failed", error_message=msg))
        record_event(db, user.id, "import.failed", "file", None, ip, {"filename": display, "error": msg})
        db.commit()
        raise HTTPException(code, msg)

    try:
        fmt = file_format(display)
    except FileProcessingError as e:
        fail(str(e), code=415)

    ds = Dataset(id=uuid.uuid4(), user_id=user.id, name=(name or Path(display).stem or "Conjunto de dados")[:150],
                 status="pending", original_filename=display, file_format=fmt)
    d = dataset_dir(ds)
    d.mkdir(parents=True, exist_ok=True)
    path = original_path(ds)
    size = 0
    try:
        with open(path, "wb") as out:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise FileTooLargeError(f"O arquivo excede o limite de {settings.max_upload_mb} MB.")
                out.write(chunk)
        validate_file_content(path, fmt)
        raw, notes = read_raw(path, fmt, settings.max_rows, settings.max_columns)
    except FileProcessingError as e:
        shutil.rmtree(d, ignore_errors=True)
        fail(str(e), size, fmt, 413 if isinstance(e, FileTooLargeError) else 400)
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise

    try:
        raw = normalize_raw(raw)
        types = infer_types(raw)
        ds.row_count, ds.column_count = len(raw), raw.shape[1]
        db.add(ds)
        db.flush()
        db.add(ImportedFile(user_id=user.id, dataset_id=ds.id, original_filename=display, file_format=fmt,
                            size_bytes=size, sha256=sha256_file(path), status="uploaded"))
        _replace_columns(db, ds, raw, types, {})
        record_event(db, user.id, "import.uploaded", "dataset", ds.id, ip,
                     {"filename": display, "rows": len(raw), "columns": raw.shape[1]})
        db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(d, ignore_errors=True)
        raise
    db.refresh(ds)
    return ds, raw, types, notes


# ---------------------------------------------------------------- confirmar
def _build_from_original(ds: Dataset, overrides: dict[str, str]):
    try:
        raw, _ = read_raw(original_path(ds), ds.file_format, settings.max_rows, settings.max_columns)
    except FileProcessingError as e:
        raise HTTPException(400, str(e))
    raw = normalize_raw(raw)
    types = infer_types(raw)
    for col, t in overrides.items():
        if col not in types:
            raise HTTPException(422, f"Coluna inexistente: {col[:60]}")
        types[col] = t
    df, invalid = build_typed_frame(raw, types)
    return raw, df, types, invalid


def confirm_dataset(db: Session, user: User, ds: Dataset, name: str | None, overrides: dict[str, str], ip: str | None) -> Dataset:
    if ds.status != "pending":
        raise HTTPException(409, "Este conjunto de dados já foi confirmado.")
    raw, df, types, invalid = _build_from_original(ds, overrides)
    write_working(df, working_path(ds))
    _replace_columns(db, ds, df, types, invalid)
    quality = build_quality_report(df, invalid)
    db.add(QualityReport(dataset_id=ds.id, stage="original", score=quality["score"], data=to_native(quality)))
    bad = sum(invalid.values())
    db.add(Transformation(dataset_id=ds.id, user_id=user.id, operation="import", params={"column_types": overrides},
                          rows_before=len(raw), rows_after=len(df), columns_before=raw.shape[1], columns_after=df.shape[1],
                          summary=f"Importação confirmada: {len(df)} registros, {df.shape[1]} colunas."
                                  + (f" {bad} valor(es) incompatíveis com o tipo foram tratados como ausentes." if bad else ""),
                          details=to_native({"column_types": types, "invalid_to_missing": invalid})))
    ds.status = "ready"
    ds.row_count, ds.column_count = len(df), df.shape[1]
    if name:
        ds.name = name.strip()[:150]
    for f in ds.files:
        f.status = "processed"
    record_event(db, user.id, "import.confirmed", "dataset", ds.id, ip, {"rows": len(df), "quality_score": quality["score"]})
    db.commit()
    db.refresh(ds)
    return ds


# ------------------------------------------------------------ transformações
def apply_dataset_transformation(db: Session, user: User, ds: Dataset, operation: str, params: dict, ip: str | None):
    df, types = load_frame(ds)
    try:
        new_df, summary, details = apply_transformation(df, operation, params)
    except DataValidationError as e:
        raise HTTPException(422, str(e))
    if new_df.shape[1] == 0:
        raise HTTPException(422, "A operação removeria todas as colunas do conjunto.")
    if len(new_df) == 0:
        raise HTTPException(422, "A operação resultaria em um conjunto sem registros e não foi aplicada.")
    new_types = frame_types(new_df)
    tmp = working_path(ds).with_suffix(".tmp")
    write_working(new_df, tmp)
    try:
        _replace_columns(db, ds, new_df, new_types, {})
        quality = build_quality_report(new_df)
        db.add(QualityReport(dataset_id=ds.id, stage="current", score=quality["score"], data=to_native(quality)))
        t = Transformation(dataset_id=ds.id, user_id=user.id, operation=operation, params=to_native(params),
                           rows_before=len(df), rows_after=len(new_df), columns_before=df.shape[1],
                           columns_after=new_df.shape[1], summary=summary, details=to_native(details))
        db.add(t)
        ds.row_count, ds.column_count = len(new_df), new_df.shape[1]
        record_event(db, user.id, f"transform.{operation}", "dataset", ds.id, ip, {"summary": summary})
        db.commit()
        os.replace(tmp, working_path(ds))
    except Exception:
        db.rollback()
        tmp.unlink(missing_ok=True)
        raise
    db.refresh(ds)
    return t, quality


def reset_dataset(db: Session, user: User, ds: Dataset, ip: str | None):
    """Restaura a cópia de trabalho a partir do arquivo original preservado."""
    if ds.status != "ready":
        raise HTTPException(409, "Confirme a importação antes de restaurar.")
    imp = db.scalar(select(Transformation).where(Transformation.dataset_id == ds.id, Transformation.operation == "import")
                    .order_by(Transformation.created_at))
    overrides = (imp.params or {}).get("column_types", {}) if imp else {}
    before_rows, before_cols = ds.row_count, ds.column_count
    raw, df, types, invalid = _build_from_original(ds, overrides)
    write_working(df, working_path(ds))
    _replace_columns(db, ds, df, types, invalid)
    quality = build_quality_report(df, invalid)
    db.add(QualityReport(dataset_id=ds.id, stage="current", score=quality["score"], data=to_native(quality)))
    db.add(Transformation(dataset_id=ds.id, user_id=user.id, operation="reset", params={}, rows_before=before_rows,
                          rows_after=len(df), columns_before=before_cols, columns_after=df.shape[1],
                          summary="Dados restaurados a partir do arquivo original.", details={}))
    ds.row_count, ds.column_count = len(df), df.shape[1]
    record_event(db, user.id, "dataset.reset", "dataset", ds.id, ip)
    db.commit()
    db.refresh(ds)
    return quality


def get_quality(db: Session, ds: Dataset) -> dict:
    reports = db.scalars(select(QualityReport).where(QualityReport.dataset_id == ds.id).order_by(QualityReport.created_at)).all()
    if not reports:
        raise HTTPException(404, "Relatório de qualidade ainda não disponível. Confirme a importação.")
    original = next((r for r in reports if r.stage == "original"), reports[0])
    return {"original": original.data, "current": reports[-1].data}


def delete_dataset(db: Session, user: User, ds: Dataset, ip: str | None) -> None:
    d = dataset_dir(ds)
    name, ds_id = ds.name, ds.id
    db.delete(ds)
    record_event(db, user.id, "dataset.deleted", "dataset", ds_id, ip, {"name": name})
    db.commit()
    shutil.rmtree(d, ignore_errors=True)
