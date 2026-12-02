import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class AnalysisRequest(BaseModel):
    kind: Literal["stats", "describe", "group_by", "distribution", "timeseries", "trend", "correlation"]
    params: dict[str, Any] = {}


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    dataset_id: uuid.UUID
    kind: str
    params: dict[str, Any]
    result: dict[str, Any]
    created_at: dt.datetime
