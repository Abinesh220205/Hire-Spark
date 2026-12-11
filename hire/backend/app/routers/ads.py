"""Platform advertisements: the admin creates them, every user (or one role) sees them in the feed / sidebar."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import Ad, Role, User
from ..services.notifier import notify
from .users import save_image

router = APIRouter(tags=["ads"])


def _safe_url(v: str | None) -> str | None:
    if not v:
        return None
    v = v.strip()
    if not (v.startswith("https://") or v.startswith("http://") or (v.startswith("/") and not v.startswith("//"))):
        raise ValueError("Links must start with https:// or be an in-app path like /courses")
    return v


class AdIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    body: str | None = Field(None, max_length=300)
    image_url: str | None = Field(None, max_length=500)
    video_url: str | None = Field(None, max_length=500)
    link_url: str | None = Field(None, max_length=500)
    cta: str = Field("Learn more", min_length=2, max_length=30)
    audience: str = Field("all", pattern="^(all|job_seeker|recruiter)$")
    placement: str = Field("both", pattern="^(feed|sidebar|both)$")
    accent: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    is_active: bool = True
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    announce: bool = False  # also send everyone in the audience a notification

    @field_validator("link_url", "image_url", "video_url")
    @classmethod
    def _urls(cls, v):
        return _safe_url(v)


def _ad(a: Ad, admin: bool = False) -> dict:
    d = {"id": a.id, "title": a.title, "body": a.body, "image_url": a.image_url, "video_url": a.video_url, "link_url": a.link_url, "cta": a.cta, "accent": a.accent}
    if admin:
        d.update(audience=a.audience, placement=a.placement, is_active=a.is_active, starts_at=a.starts_at, ends_at=a.ends_at,
                 impressions=a.impressions, clicks=a.clicks, ctr=round(100 * a.clicks / a.impressions, 1) if a.impressions else 0.0, created_at=a.created_at)
    return d


@router.get("/ads")
def serve_ads(placement: str = "feed", limit: int = Query(6, ge=1, le=10), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(Ad).where(Ad.is_active.is_(True), or_(Ad.audience == "all", Ad.audience == user.role.value),
                                       or_(Ad.placement == "both", Ad.placement == placement)).order_by(Ad.id.desc())).all()
    live = []
    for a in rows:
        s, e = a.starts_at, a.ends_at
        s = s.replace(tzinfo=timezone.utc) if s and not s.tzinfo else s
        e = e.replace(tzinfo=timezone.utc) if e and not e.tzinfo else e
        if (s and now < s) or (e and now > e):
            continue
        live.append(a)
    live = live[:limit]
    for a in live:
        a.impressions += 1
    db.commit()
    return [_ad(a) for a in live]


@router.post("/ads/{ad_id}/click")
def ad_click(ad_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    a = db.get(Ad, ad_id)
    if not a:
        raise HTTPException(404, "Ad not found")
    a.clicks += 1
    db.commit()
    return {"link_url": a.link_url}


@router.get("/admin/ads")
def list_ads(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [_ad(a, True) for a in db.scalars(select(Ad).order_by(Ad.id.desc()))]


@router.post("/admin/ads", status_code=201)
def create_ad(data: AdIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if data.starts_at and data.ends_at and data.ends_at <= data.starts_at:
        raise HTTPException(422, "The end time must be after the start time")
    ad = Ad(created_by=admin.id, **data.model_dump(exclude={"announce"}))
    db.add(ad)
    db.flush()
    notified = 0
    if data.announce:
        q = select(User).where(User.is_active.is_(True), User.role != Role.admin)
        if data.audience != "all":
            q = q.where(User.role == Role(data.audience))
        for u in db.scalars(q.limit(5000)):
            if notify(db, u.id, "ad", data.title, data.body, link=data.link_url or "/feed"):
                notified += 1
    db.commit()
    return {**_ad(ad, True), "notified": notified}


@router.put("/admin/ads/{ad_id}")
def update_ad(ad_id: int, data: AdIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    a = db.get(Ad, ad_id)
    if not a:
        raise HTTPException(404, "Ad not found")
    for k, v in data.model_dump(exclude={"announce"}).items():
        setattr(a, k, v)
    db.commit()
    return _ad(a, True)


@router.delete("/admin/ads/{ad_id}", status_code=204)
def delete_ad(ad_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    a = db.get(Ad, ad_id)
    if not a:
        raise HTTPException(404, "Ad not found")
    db.delete(a)
    db.commit()


@router.post("/admin/ads/image")
async def upload_ad_image(file: UploadFile = File(...), _: User = Depends(require_admin)):
    return {"url": save_image(await file.read())}
