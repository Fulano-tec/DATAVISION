"""Cadastro, autenticação e proteção básica contra força bruta."""
from __future__ import annotations

import datetime as dt
import threading
import time

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, needs_rehash, verify_password
from app.models import User

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60


class LoginRateLimiter:
    """Limitador em memória (por processo). Para múltiplas instâncias, use Redis."""

    def __init__(self):
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str) -> list[float]:
        now = time.monotonic()
        recent = [t for t in self._fails.get(key, []) if now - t < WINDOW_SECONDS]
        self._fails[key] = recent
        return recent

    def check(self, key: str) -> None:
        with self._lock:
            if len(self._recent(key)) >= MAX_FAILURES:
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Tente novamente em alguns minutos.")

    def fail(self, key: str) -> None:
        with self._lock:
            self._recent(key).append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)


limiter = LoginRateLimiter()


def register_user(db: Session, email: str, password: str, full_name: str) -> User:
    email = email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Este e-mail já está cadastrado.")
    user = User(email=email, full_name=full_name.strip(), password_hash=hash_password(password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Este e-mail já está cadastrado.")
    return user


def authenticate(db: Session, email: str, password: str, ip: str | None) -> User:
    email = email.strip().lower()
    key = f"{email}|{ip}"
    limiter.check(key)
    user = db.scalar(select(User).where(User.email == email))
    ok = verify_password(password, user.password_hash if user else None)
    if not user or not ok or not user.is_active:
        limiter.fail(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha inválidos.")
    limiter.reset(key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = dt.datetime.now(dt.timezone.utc)
    return user
