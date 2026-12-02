from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_owned_dataset
from app.database.connection import get_db
from app.models import Analysis, AIQuery, AuditEvent, Dataset, ImportedFile, QualityReport, Report, Transformation, User
from app.schemas.analytics import AnalysisOut, AnalysisRequest
from app.services import analytics_service as an
from app.services import dataset_service as svc
from app.utils.serialization import to_native

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/dashboard")
def dashboard(dataset_id: str | None = Query(default=None), user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    datasets = db.scalars(select(Dataset).where(Dataset.user_id == user.id).order_by(Dataset.created_at.desc())).all()
    ready = [d for d in datasets if d.status == "ready"]
    ids = [d.id for d in datasets]
    latest: dict = {}
    if ids:
        for r in db.scalars(select(QualityReport).where(QualityReport.dataset_id.in_(ids)).order_by(QualityReport.created_at)):
            latest[r.dataset_id] = r.score
    scores = [latest[d.id] for d in ready if d.id in latest]

    def count(model, *conds):
        return db.scalar(select(func.count()).select_from(model).where(*conds)) or 0

    totals = {"datasets": len(ready), "records": sum(d.row_count for d in ready),
              "files": count(ImportedFile, ImportedFile.user_id == user.id, ImportedFile.status != "failed"),
              "reports": count(Report, Report.user_id == user.id), "queries": count(AIQuery, AIQuery.user_id == user.id)}
    activity = db.scalars(select(AuditEvent).where(AuditEvent.user_id == user.id).order_by(AuditEvent.created_at.desc()).limit(8)).all()
    names = {d.id: d.name for d in datasets}
    history = db.scalars(select(Transformation).where(Transformation.user_id == user.id)
                         .order_by(Transformation.created_at.desc()).limit(8)).all()
    out = {
        "totals": totals,
        "average_quality": round(sum(scores) / len(scores), 1) if scores else None,
        "datasets": [{"id": str(d.id), "name": d.name, "row_count": d.row_count, "quality_score": latest.get(d.id)} for d in ready],
        "recent_activity": [{"action": e.action, "details": e.details, "created_at": e.created_at.isoformat()} for e in activity],
        "processing_history": [{"id": str(t.id), "dataset": names.get(t.dataset_id), "operation": t.operation, "summary": t.summary,
                                "created_at": t.created_at.isoformat()} for t in history],
        "selected": None,
    }
    chosen = next((d for d in ready if str(d.id) == dataset_id), None) if dataset_id else (ready[0] if ready else None)
    if dataset_id and chosen is None:
        raise HTTPException(404, "Conjunto de dados não encontrado.")
    if chosen:
        df, types = svc.load_frame(chosen)
        q = svc.get_quality(db, chosen)["current"]
        out["selected"] = to_native({
            "id": str(chosen.id), "name": chosen.name, "rows": len(df), "columns": df.shape[1],
            "quality": {k: q[k] for k in ("score", "duplicate_rows", "missing_cells", "inconsistent_cells")},
            "charts": an.auto_charts(df, types, 4),
        })
    return out


@router.get("/{dataset_id}/summary")
def summary(ds: Dataset = Depends(get_owned_dataset)):
    df, types = svc.load_frame(ds)
    return an.describe_dataset(df, types)


@router.get("/{dataset_id}/suggestions")
def suggestions(ds: Dataset = Depends(get_owned_dataset)):
    df, types = svc.load_frame(ds)
    return an.auto_suggestions(df, types)


@router.get("/{dataset_id}/charts")
def charts(max_charts: int = Query(6, ge=1, le=10), ds: Dataset = Depends(get_owned_dataset)):
    df, types = svc.load_frame(ds)
    return an.auto_charts(df, types, max_charts)


@router.post("/{dataset_id}/run", response_model=AnalysisOut)
def run(body: AnalysisRequest, ds: Dataset = Depends(get_owned_dataset), user: User = Depends(get_current_user),
        db: Session = Depends(get_db)):
    df, types = svc.load_frame(ds)
    try:
        result = an.run_analysis(df, types, body.kind, body.params)
    except an.AnalysisError as e:
        raise HTTPException(422, str(e))
    row = Analysis(dataset_id=ds.id, user_id=user.id, kind=body.kind, params=to_native(body.params), result=to_native(result))
    db.add(row)
    db.commit()
    return row


@router.get("/{dataset_id}/history", response_model=list[AnalysisOut])
def history(ds: Dataset = Depends(get_owned_dataset), db: Session = Depends(get_db)):
    return db.scalars(select(Analysis).where(Analysis.dataset_id == ds.id).order_by(Analysis.created_at.desc()).limit(50)).all()
