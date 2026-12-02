import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models import AIQuery, Analysis, AuditEvent, Dataset, ImportedFile, Transformation, User

router = APIRouter(prefix="/history", tags=["history"])


def _iso(d):
    return d.isoformat() if d else None


@router.get("")
def history(kind: Literal["activity", "imports", "transformations", "analyses", "queries"] = "activity",
            dataset_id: uuid.UUID | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    names = {d.id: d.name for d in db.scalars(select(Dataset).where(Dataset.user_id == user.id))}
    if dataset_id and dataset_id not in names:
        raise HTTPException(404, "Conjunto de dados não encontrado.")

    def page(model, order, *extra):
        q = select(model).where(model.user_id == user.id, *extra)
        if dataset_id and hasattr(model, "dataset_id"):
            q = q.where(model.dataset_id == dataset_id)
        return db.scalars(q.order_by(order.desc()).limit(limit).offset(offset)).all()

    items = []
    if kind == "activity":
        for e in page(AuditEvent, AuditEvent.created_at):
            ds_id = e.entity_id if e.entity_type == "dataset" else None
            items.append({"id": str(e.id), "kind": kind, "title": e.action, "detail": e.details,
                          "dataset_id": ds_id, "dataset_name": names.get(uuid.UUID(ds_id)) if ds_id else None,
                          "status": None, "created_at": _iso(e.created_at)})
    elif kind == "imports":
        for f in page(ImportedFile, ImportedFile.created_at):
            items.append({"id": str(f.id), "kind": kind, "title": f.original_filename,
                          "detail": {"size_bytes": f.size_bytes, "format": f.file_format, "error": f.error_message},
                          "dataset_id": str(f.dataset_id) if f.dataset_id else None, "dataset_name": names.get(f.dataset_id),
                          "status": f.status, "created_at": _iso(f.created_at)})
    elif kind == "transformations":
        for t in page(Transformation, Transformation.created_at):
            items.append({"id": str(t.id), "kind": kind, "title": t.operation, "detail": {"summary": t.summary, "params": t.params,
                          "rows_before": t.rows_before, "rows_after": t.rows_after},
                          "dataset_id": str(t.dataset_id), "dataset_name": names.get(t.dataset_id), "status": None,
                          "created_at": _iso(t.created_at)})
    elif kind == "analyses":
        for a in page(Analysis, Analysis.created_at):
            items.append({"id": str(a.id), "kind": kind, "title": a.kind, "detail": {"params": a.params},
                          "dataset_id": str(a.dataset_id), "dataset_name": names.get(a.dataset_id), "status": None,
                          "created_at": _iso(a.created_at)})
    else:
        for q in page(AIQuery, AIQuery.created_at):
            items.append({"id": str(q.id), "kind": kind, "title": q.question, "detail": {"answer": q.answer, "mode": q.mode},
                          "dataset_id": str(q.dataset_id), "dataset_name": names.get(q.dataset_id), "status": q.status,
                          "created_at": _iso(q.created_at)})
    return items


@router.delete("/imports/{file_id}", status_code=204)
def delete_import(file_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = db.scalar(select(ImportedFile).where(ImportedFile.id == file_id, ImportedFile.user_id == user.id))
    if f is None:
        raise HTTPException(404, "Registro não encontrado.")
    if f.dataset_id is not None:
        raise HTTPException(409, "Este arquivo pertence a um conjunto de dados; exclua o conjunto para removê-lo.")
    db.delete(f)
    db.commit()
    return Response(status_code=204)
