"""Dependências do FastAPI: sessão, usuário autenticado e posse de recursos (checada no servidor)."""
from __future__ import annotations

import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.connection import get_db
from app.models import Dataset, User

bearer = HTTPBearer(auto_error=False)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autenticado.", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    user_id = decode_access_token(creds.credentials)
    if user_id is None:
        raise unauthorized
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


def get_owned_dataset(dataset_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Dataset:
    """Retorna o dataset SOMENTE se pertencer ao usuário; caso contrário 404 (não revela existência)."""
    ds = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == user.id))
    if ds is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conjunto de dados não encontrado.")
    return ds


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
