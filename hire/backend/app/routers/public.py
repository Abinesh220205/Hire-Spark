"""Unauthenticated endpoints that power the marketing landing page."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Application, Company, Job, Role, User
from ..schemas import CompanyOut
from .jobs import job_out

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/landing")
def landing(db: Session = Depends(get_db)):
    n = lambda stmt: db.scalar(stmt) or 0
    live = (Job.is_active.is_(True), Job.is_flagged.is_(False))
    top = db.execute(
        select(Company, func.count(Job.id).label("open")).join(Job, Job.company_id == Company.id)
        .where(*live).group_by(Company.id).order_by(func.count(Job.id).desc(), Company.name).limit(8)
    ).all()
    cats = db.execute(
        select(Job.role_track, func.count(Job.id)).where(*live).group_by(Job.role_track).order_by(func.count(Job.id).desc()).limit(8)
    ).all()
    latest = db.scalars(select(Job).where(*live).order_by(Job.created_at.desc()).limit(6)).all()
    return {
        "stats": {
            "jobs": n(select(func.count(Job.id)).where(*live)),
            "companies": n(select(func.count(Company.id))),
            "professionals": n(select(func.count(User.id)).where(User.role != Role.admin)),
            "applications": n(select(func.count(Application.id))),
        },
        "featured_companies": [{**CompanyOut.model_validate(c).model_dump(), "open_jobs": cnt} for c, cnt in top],
        "trending_categories": [{"name": name, "jobs": cnt} for name, cnt in cats],
        "latest_jobs": [job_out(db, j, None).model_dump(mode="json") for j in latest],
        "sample_data_notice": "Companies in this demo build are fictional.",
    }
