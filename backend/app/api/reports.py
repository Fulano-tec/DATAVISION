import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import client_ip, get_current_user
from app.database.connection import get_db
from app.models import AIQuery, Dataset, Report, Transformation, User
from app.schemas.reports import ReportCreate, ReportOut, ReportSummary
from app.services import dataset_service as svc
from app.services.report_service import build_report_content, report_to_csv, report_to_xlsx
from app.utils.audit import record_event
from app.utils.serialization import to_native
from app.api.datasets import MEDIA, slug

router = APIRouter(prefix="/reports", tags=["reports"])


def _owned_report(db: Session, user: User, report_id: uuid.UUID) -> Report:
    r = db.scalar(select(Report).where(Report.id == report_id, Report.user_id == user.id))
    if r is None:
        raise HTTPException(404, "Relatório não encontrado.")
    return r


@router.post("", response_model=ReportOut, status_code=201)
def create(body: ReportCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ds = db.scalar(select(Dataset).where(Dataset.id == body.dataset_id, Dataset.user_id == user.id))
    if ds is None:
        raise HTTPException(404, "Conjunto de dados não encontrado.")
    df, types = svc.load_frame(ds)
    quality = svc.get_quality(db, ds)["current"]
    trans = db.scalars(select(Transformation).where(Transformation.dataset_id == ds.id).order_by(Transformation.created_at)).all()
    qq = select(AIQuery).where(AIQuery.dataset_id == ds.id, AIQuery.user_id == user.id, AIQuery.status == "ok")
    if body.include_query_ids is not None:
        qq = qq.where(AIQuery.id.in_(body.include_query_ids))
    queries = db.scalars(qq.order_by(AIQuery.created_at.desc()).limit(10)).all()
    content = build_report_content(
        body.title.strip(), {"name": ds.name, "original_filename": ds.original_filename, "rows": ds.row_count, "columns": ds.column_count},
        df, types, quality,
        [{"operation": t.operation, "summary": t.summary, "created_at": t.created_at.isoformat()} for t in trans],
        [{"question": q.question, "answer": q.answer, "mode": q.mode, "created_at": q.created_at.isoformat()} for q in queries])
    row = Report(dataset_id=ds.id, user_id=user.id, title=body.title.strip(), content=to_native(content))
    db.add(row)
    db.flush()
    record_event(db, user.id, "report.created", "report", row.id, client_ip(request), {"dataset": ds.name})
    db.commit()
    return row


@router.get("", response_model=list[ReportSummary])
def list_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc())).all()


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owned_report(db, user, report_id)


@router.get("/{report_id}/export")
def export(report_id: uuid.UUID, format: Literal["csv", "xlsx"] = "xlsx", user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    r = _owned_report(db, user, report_id)
    body = report_to_csv(r.content) if format == "csv" else report_to_xlsx(r.content)
    return Response(content=body, media_type=MEDIA[format],
                    headers={"Content-Disposition": f'attachment; filename="relatorio_{slug(r.title)}.{format}"'})


@router.delete("/{report_id}", status_code=204)
def delete(report_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = _owned_report(db, user, report_id)
    db.delete(r)
    record_event(db, user.id, "report.deleted", "report", report_id, client_ip(request))
    db.commit()
    return Response(status_code=204)
