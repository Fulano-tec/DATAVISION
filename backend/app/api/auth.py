from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.dependencies import client_ip, get_current_user
from app.core.security import create_access_token
from app.database.connection import get_db
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services import authentication_service as auth
from app.utils.audit import record_event

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    user = auth.register_user(db, body.email, body.password, body.full_name)
    record_event(db, user.id, "auth.registered", "user", user.id, client_ip(request))
    db.commit()
    return user


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    try:
        user = auth.authenticate(db, body.email, body.password, ip)
    except HTTPException:
        record_event(db, None, "auth.login_failed", "user", None, ip, {"email": body.email[:120]})
        db.commit()
        raise
    token, expires = create_access_token(user.id)
    record_event(db, user.id, "auth.login", "user", user.id, ip)
    db.commit()
    return TokenResponse(access_token=token, expires_in=expires)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Tokens são stateless; o cliente descarta o token. Aqui registramos o evento para auditoria."""
    record_event(db, user.id, "auth.logout", "user", user.id, client_ip(request))
    db.commit()
    return Response(status_code=204)
