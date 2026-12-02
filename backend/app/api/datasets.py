import re
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import client_ip, get_current_user, get_owned_dataset
from app.database.connection import get_db
from app.models import Dataset, Transformation, User
from app.schemas.datasets import (ConfirmRequest, DatasetDetail, DatasetOut, PreviewOut, RenameRequest, TransformRequest,
                                  TransformationOut, TransformResult, UploadOut)
from app.services import dataset_service as svc
from app.services.report_service import dataframe_to_csv, dataframe_to_xlsx

router = APIRouter(prefix="/datasets", tags=["datasets"])

MEDIA = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")[:60] or "dados"


@router.get("", response_model=list[DatasetOut])
def list_datasets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Dataset).where(Dataset.user_id == user.id).order_by(Dataset.created_at.desc())).all()


@router.post("/upload", response_model=UploadOut, status_code=201)
def upload(request: Request, file: UploadFile = File(...), name: str | None = Form(default=None),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > settings.max_upload_bytes + 1024 * 1024:
        raise HTTPException(413, f"O arquivo excede o limite de {settings.max_upload_mb} MB.")
    if name is not None:
        name = name.strip()[:150] or None
    ds, raw, types, notes = svc.create_pending_dataset(db, user, file, name, client_ip(request))
    return {"dataset": ds, "preview": svc.preview_payload(raw, types, 0, settings.preview_rows), "header_notes": notes}


@router.get("/{dataset_id}", response_model=DatasetDetail)
def get_dataset(ds: Dataset = Depends(get_owned_dataset)):
    return ds


@router.patch("/{dataset_id}", response_model=DatasetDetail)
def rename(body: RenameRequest, ds: Dataset = Depends(get_owned_dataset), db: Session = Depends(get_db)):
    ds.name = body.name.strip()
    db.commit()
    return ds


@router.get("/{dataset_id}/preview", response_model=PreviewOut)
def preview(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), ds: Dataset = Depends(get_owned_dataset)):
    if ds.status == "pending":
        return svc.load_pending_preview(ds, offset, limit)
    df, types = svc.load_frame(ds)
    return svc.preview_payload(df, types, offset, limit)


@router.post("/{dataset_id}/confirm", response_model=DatasetDetail)
def confirm(body: ConfirmRequest, request: Request, ds: Dataset = Depends(get_owned_dataset),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.confirm_dataset(db, user, ds, body.name, dict(body.column_types), client_ip(request))


@router.get("/{dataset_id}/quality")
def quality(ds: Dataset = Depends(get_owned_dataset), db: Session = Depends(get_db)):
    return svc.get_quality(db, ds)


@router.post("/{dataset_id}/transform", response_model=TransformResult)
def transform(body: TransformRequest, request: Request, ds: Dataset = Depends(get_owned_dataset),
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t, q = svc.apply_dataset_transformation(db, user, ds, body.operation, body.params, client_ip(request))
    return {"transformation": t, "dataset": ds, "quality": q}


@router.get("/{dataset_id}/transformations", response_model=list[TransformationOut])
def transformations(ds: Dataset = Depends(get_owned_dataset), db: Session = Depends(get_db)):
    return db.scalars(select(Transformation).where(Transformation.dataset_id == ds.id)
                      .order_by(Transformation.created_at.desc())).all()


@router.post("/{dataset_id}/reset")
def reset(request: Request, ds: Dataset = Depends(get_owned_dataset), user: User = Depends(get_current_user),
          db: Session = Depends(get_db)):
    quality = svc.reset_dataset(db, user, ds, client_ip(request))
    return {"dataset": DatasetDetail.model_validate(ds), "quality": quality}


@router.get("/{dataset_id}/export")
def export(format: Literal["csv", "xlsx"] = "csv", ds: Dataset = Depends(get_owned_dataset)):
    df, _ = svc.load_frame(ds)
    body = dataframe_to_csv(df) if format == "csv" else dataframe_to_xlsx(df)
    return Response(content=body, media_type=MEDIA[format],
                    headers={"Content-Disposition": f'attachment; filename="{slug(ds.name)}.{format}"'})


@router.delete("/{dataset_id}", status_code=204)
def delete(request: Request, ds: Dataset = Depends(get_owned_dataset), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    svc.delete_dataset(db, user, ds, client_ip(request))
    return Response(status_code=204)
