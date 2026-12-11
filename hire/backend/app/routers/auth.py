from fastapi import APIRouter, Depends, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.orm import Session

import secrets

from pydantic import BaseModel

from ..config import get_settings
from ..database import get_db
from ..models import Company, CompanyMember, Role, User, UserProfile
from ..schemas import LoginIn, RefreshIn, RegisterIn, TokenOut
from ..security import (
    create_access_token, create_refresh_token, decode_token, hash_password, verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)


def _tokens(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), refresh_token=create_refresh_token(user.id))


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit("20/minute")
def register(request: Request, data: RegisterIn, db: Session = Depends(get_db)):
    if data.role == Role.admin:
        raise HTTPException(403, "Admin accounts cannot be self-registered")
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(409, "Email already registered")
    user = User(
        email=data.email.lower(), password_hash=hash_password(data.password),
        full_name=data.full_name, role=data.role,
    )
    user.profile = UserProfile()
    db.add(user)
    db.flush()
    if data.role == Role.recruiter:
        if not data.company_name:
            raise HTTPException(422, "company_name is required for recruiter accounts")
        company = db.scalar(select(Company).where(Company.name == data.company_name))
        if not company:
            company = Company(name=data.company_name, is_verified=False)  # admin verifies later
            db.add(company)
            db.flush()
        db.add(CompanyMember(company_id=company.id, user_id=user.id, title="Recruiter"))
    db.commit()
    return _tokens(user)


@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")
def login(request: Request, data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(403, "Account disabled")
    return _tokens(user)


@router.post("/refresh", response_model=TokenOut)
def refresh(data: RefreshIn, db: Session = Depends(get_db)):
    user_id = decode_token(data.refresh_token, "refresh")
    user = db.get(User, user_id) if user_id else None
    if not user or not user.is_active:
        raise HTTPException(401, "Invalid refresh token")
    return _tokens(user)


# ---------------- Google sign-in ----------------
settings = get_settings()


class GoogleIn(BaseModel):
    credential: str  # the Google ID token (JWT) returned by Google Identity Services


def verify_google_token(credential: str) -> dict:
    """Verify a Google ID token (signature, audience, expiry). Separate function so tests can replace it."""
    from google.auth.transport import requests as g_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credential, g_requests.Request(), settings.google_client_id)


@router.get("/config")
def public_config():
    """Public client configuration (no secrets): lets the web app show the Google button without a rebuild."""
    return {"google_client_id": settings.google_client_id}


@router.post("/google", response_model=TokenOut)
@limiter.limit("20/minute")
def google_login(request: Request, data: GoogleIn, db: Session = Depends(get_db)):
    if not settings.google_client_id:
        raise HTTPException(503, "Google sign-in is not configured on this server (set GOOGLE_CLIENT_ID).")
    try:
        info = verify_google_token(data.credential)
    except Exception:
        raise HTTPException(401, "Google sign-in could not be verified")
    email = (info.get("email") or "").lower()
    if not email or not info.get("email_verified"):
        raise HTTPException(401, "Your Google email address is not verified")
    sub = str(info.get("sub", ""))
    user = db.scalar(select(User).where(User.google_sub == sub)) or db.scalar(select(User).where(User.email == email))
    if user:
        if not user.is_active:
            raise HTTPException(403, "Account disabled")
        if not user.google_sub:
            user.google_sub = sub  # link an existing email account to this Google identity
    else:
        user = User(email=email, full_name=(info.get("name") or email.split("@")[0])[:150], role=Role.job_seeker,
                    password_hash=hash_password(secrets.token_urlsafe(24)), google_sub=sub)
        user.profile = UserProfile()
        db.add(user)
    db.commit()
    return _tokens(user)
