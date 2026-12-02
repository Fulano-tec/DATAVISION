import datetime as dt
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ReportCreate(BaseModel):
    dataset_id: uuid.UUID
    title: str = Field(min_length=1, max_length=150)
    include_query_ids: list[uuid.UUID] | None = None  # None = últimas 10 consultas


class ReportSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    dataset_id: uuid.UUID
    title: str
    created_at: dt.datetime


class ReportOut(ReportSummary):
    content: dict[str, Any]
