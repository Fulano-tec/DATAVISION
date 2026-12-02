import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AIQueryRequest(BaseModel):
    dataset_id: uuid.UUID
    question: str = Field(min_length=3, max_length=500)
    mode: Literal["auto", "deterministic", "ai"] = "auto"


class AIQueryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    dataset_id: uuid.UUID
    question: str
    mode: str
    status: str
    plan: dict[str, Any] | None
    result: dict[str, Any] | None
    answer: str
    warnings: list[str]
    created_at: dt.datetime


class AIStatus(BaseModel):
    ai_configured: bool
    provider: str | None = None
    model: str | None = None
