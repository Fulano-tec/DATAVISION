import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ColumnType = Literal["integer", "float", "boolean", "datetime", "text"]
Operation = Literal["remove_duplicates", "fill_missing", "standardize_text", "convert_type", "normalize_dates",
                    "drop_empty_columns", "filter_rows", "select_columns"]


class ColumnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    position: int
    dtype: str
    null_count: int
    unique_count: int
    invalid_count: int


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    status: str
    original_filename: str
    file_format: str
    row_count: int
    column_count: int
    created_at: dt.datetime
    updated_at: dt.datetime


class DatasetDetail(DatasetOut):
    columns: list[ColumnOut] = []


class PreviewOut(BaseModel):
    columns: list[dict[str, str]]
    rows: list[list[Any]]
    total_rows: int
    offset: int
    limit: int


class UploadOut(BaseModel):
    dataset: DatasetDetail
    preview: PreviewOut
    header_notes: list[str]


class ConfirmRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    column_types: dict[str, ColumnType] = {}


class TransformRequest(BaseModel):
    operation: Operation
    params: dict[str, Any] = {}


class TransformationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    operation: str
    params: dict[str, Any]
    rows_before: int
    rows_after: int
    columns_before: int
    columns_after: int
    summary: str
    details: dict[str, Any]
    created_at: dt.datetime


class TransformResult(BaseModel):
    transformation: TransformationOut
    dataset: DatasetDetail
    quality: dict[str, Any]


class RenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
