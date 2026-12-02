from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import client_ip, get_current_user
from app.database.connection import get_db
from app.models import AIQuery, Dataset, User
from app.schemas.ai import AIQueryOut, AIQueryRequest, AIStatus
from app.services import dataset_service as svc
from app.services.ai_service import AIConfig, AIProviderError, answer_question
from app.services.analytics_service import AnalysisError
from app.utils.audit import record_event
from app.utils.serialization import to_native

router = APIRouter(prefix="/ai", tags=["ai"])


def ai_config() -> AIConfig:
    return AIConfig(settings.ai_provider.strip().lower(), settings.ai_api_key, settings.ai_base_url, settings.ai_model,
                    settings.ai_timeout, settings.ai_send_samples)


@router.get("/status", response_model=AIStatus)
def status(user: User = Depends(get_current_user)):
    cfg = ai_config()
    return AIStatus(ai_configured=cfg.configured, provider=cfg.provider or None if cfg.configured else None,
                    model=cfg.model if cfg.configured else None)


@router.post("/query", response_model=AIQueryOut)
def query(body: AIQueryRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ds = db.scalar(select(Dataset).where(Dataset.id == body.dataset_id, Dataset.user_id == user.id))
    if ds is None:
        raise HTTPException(404, "Conjunto de dados não encontrado.")
    df, types = svc.load_frame(ds)
    quality = svc.get_quality(db, ds)["current"]
    try:
        r = answer_question(df, types, body.question, quality, ai_config(), body.mode)
    except AIProviderError as e:
        raise HTTPException(503, str(e))
    except AnalysisError as e:
        raise HTTPException(422, str(e))
    row = AIQuery(dataset_id=ds.id, user_id=user.id, question=body.question.strip(), mode=r["mode"], status=r["status"],
                  plan=to_native(r["plan"]), result=to_native(r["result"]), answer=r["answer"], warnings=r["warnings"])
    db.add(row)
    record_event(db, user.id, "ai.query", "dataset", ds.id, client_ip(request), {"mode": r["mode"], "status": r["status"]})
    db.commit()
    return row


@router.get("/history", response_model=list[AIQueryOut])
def history(dataset_id: str | None = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(AIQuery).where(AIQuery.user_id == user.id)
    if dataset_id:
        q = q.where(AIQuery.dataset_id == dataset_id)
    return db.scalars(q.order_by(AIQuery.created_at.desc()).limit(50)).all()
