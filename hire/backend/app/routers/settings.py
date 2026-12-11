"""Account settings: notification + privacy preferences, password, deactivation."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..security import hash_password, verify_password
from ..services import prefs

router = APIRouter(prefix="/settings", tags=["settings"])


class NotificationPrefs(BaseModel):
    email: bool | None = None
    messages: bool | None = None
    network: bool | None = None
    jobs: bool | None = None
    applications: bool | None = None
    social: bool | None = None
    marketing: bool | None = None


class PrivacyPrefs(BaseModel):
    profile_visibility: str | None = Field(None, pattern="^(public|connections)$")
    show_viewer_identity: bool | None = None
    allow_messages_from: str | None = Field(None, pattern="^(everyone|connections)$")
    show_in_search: bool | None = None
    show_followers: bool | None = None


class SettingsIn(BaseModel):
    notifications: NotificationPrefs | None = None
    privacy: PrivacyPrefs | None = None


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=72)


class DeactivateIn(BaseModel):
    password: str


@router.get("")
def get_settings(user: User = Depends(get_current_user)):
    return {**prefs.merged(user.settings), "email": user.email, "has_google": bool(user.google_sub)}


@router.put("")
def update_settings(data: SettingsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cur = prefs.merged(user.settings)
    for group in ("notifications", "privacy"):
        patch = getattr(data, group)
        if patch:
            cur[group].update(patch.model_dump(exclude_none=True))
    user.settings = cur  # reassign so the JSON change is tracked
    db.commit()
    return {**cur, "email": user.email, "has_google": bool(user.google_sub)}


@router.post("/password")
def change_password(data: PasswordIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect")
    if data.current_password == data.new_password:
        raise HTTPException(422, "Choose a different password")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"ok": True}


@router.post("/deactivate")
def deactivate(data: DeactivateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Disables the account (it disappears from search and can no longer sign in). Data is kept so an admin can restore it."""
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(403, "Password is incorrect")
    user.is_active = False
    db.commit()
    return {"ok": True}
