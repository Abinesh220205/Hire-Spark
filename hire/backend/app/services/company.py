"""Company badges (automatic + awarded by the platform admin) and card helpers."""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Company, CompanyBadge, CompanyFollow, Job
from . import billing
from .windows import apply_status

# code -> (label, description, colour, awarded_by_admin)
CATALOG = {
    "official": ("Official", "The official Hire Spark platform account", "#F97316", False),
    "verified": ("Verified", "Identity and business details checked by Hire Spark", "#059669", False),
    "actively_hiring": ("Actively hiring", "Has jobs open for applications right now", "#2563EB", False),
    "pro_employer": ("Pro employer", "Subscribes to a Hire Spark hiring plan", "#7C3AED", False),
    "top_employer": ("Top employer", "Recognised by Hire Spark for an outstanding candidate experience", "#D97706", True),
    "fast_responder": ("Fast responder", "Replies to applicants quickly", "#0891B2", True),
    "fresher_friendly": ("Fresher friendly", "Hires and mentors fresh graduates", "#DB2777", True),
    "great_culture": ("Great culture", "Highly rated workplace culture", "#16A34A", True),
}
ADMIN_AWARDABLE = {k for k, v in CATALOG.items() if v[3]}


def _badge(code: str) -> dict:
    label, desc, color, _ = CATALOG[code]
    return {"code": code, "label": label, "description": desc, "color": color}


def badges_for(db: Session, c: Company) -> list[dict]:
    codes: list[str] = []
    if c.is_platform:
        codes.append("official")
    if c.is_verified:
        codes.append("verified")
    open_jobs = [j for j in db.scalars(select(Job).where(Job.company_id == c.id, Job.is_active.is_(True))) if apply_status(j.apply_start, j.apply_deadline) == "open"]
    if open_jobs:
        codes.append("actively_hiring")
    if billing.company_has_plan(db, c.id):
        codes.append("pro_employer")
    codes += [b for b in db.scalars(select(CompanyBadge.code).where(CompanyBadge.company_id == c.id)) if b in CATALOG and b not in codes]
    return [_badge(x) for x in codes]


def company_card(db: Session, c: Company, me_id: int | None = None) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": c.id, "name": c.name, "industry": c.industry, "location": c.location, "tagline": c.tagline, "logo_color": c.logo_color,
        "logo_url": c.logo_url, "is_verified": c.is_verified, "is_platform": c.is_platform,
        "followers": db.scalar(select(func.count(CompanyFollow.id)).where(CompanyFollow.company_id == c.id)) or 0,
        "open_jobs": sum(1 for j in db.scalars(select(Job).where(Job.company_id == c.id, Job.is_active.is_(True))) if apply_status(j.apply_start, j.apply_deadline, now) == "open"),
        "following": bool(me_id and db.scalar(select(CompanyFollow.id).where(CompanyFollow.company_id == c.id, CompanyFollow.user_id == me_id))),
        "badges": badges_for(db, c),
    }
