import shutil

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import client_ip, get_current_user
from app.core.security import hash_password, verify_password
from app.database.connection import get_db
from app.models import User
from app.schemas.auth import ChangePasswordRequest, UpdateProfileRequest, UserOut
from app.utils.audit import record_event

router = APIRouter(prefix="/users", tags=["users"])


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: UpdateProfileRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.full_name = body.full_name.strip()
    db.commit()
    return user


@router.post("/me/password", status_code=204)
def change_password(body: ChangePasswordRequest, request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Senha atual incorreta.")
    user.password_hash = hash_password(body.new_password)
    record_event(db, user.id, "auth.password_changed", "user", user.id, client_ip(request))
    db.commit()
    return Response(status_code=204)


@router.delete("/me", status_code=204)
def delete_me(body: DeleteAccountRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "Senha incorreta.")
    folder = (settings.storage_path / str(user.id)).resolve()
    db.delete(user)
    db.commit()
    if settings.storage_path in folder.parents:
        shutil.rmtree(folder, ignore_errors=True)
    return Response(status_code=204)
