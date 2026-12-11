from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin, require_recruiter
from ..models import (
    Application, Company, CompanyBadge, CompanyMember, Job, Order, Post, Report, Role, Stage, User,
)
from ..schemas import ReportIn
from ..services.company import ADMIN_AWARDABLE, CATALOG
from ..services.notifier import notify

router = APIRouter(tags=["admin"])


@router.post("/reports", status_code=201)
def file_report(data: ReportIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if data.target_type not in {"job", "user", "post", "company"}:
        raise HTTPException(422, "Invalid target_type")
    db.add(Report(reporter_id=user.id, target_type=data.target_type, target_id=data.target_id, reason=data.reason))
    db.commit()
    return {"ok": True}


@router.get("/admin/stats")
def stats(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    n = lambda stmt: db.scalar(stmt) or 0
    return {
        "users": n(select(func.count(User.id))),
        "job_seekers": n(select(func.count(User.id)).where(User.role == Role.job_seeker)),
        "recruiters": n(select(func.count(User.id)).where(User.role == Role.recruiter)),
        "companies": n(select(func.count(Company.id))),
        "unverified_companies": n(select(func.count(Company.id)).where(Company.is_verified.is_(False), Company.is_sample.is_(False))),
        "jobs": n(select(func.count(Job.id))),
        "flagged_jobs": n(select(func.count(Job.id)).where(Job.is_flagged.is_(True))),
        "applications": n(select(func.count(Application.id))),
        "posts": n(select(func.count(Post.id))),
        "open_reports": n(select(func.count(Report.id)).where(Report.status == "open")),
        "revenue_paise": n(select(func.sum(Order.amount_paise)).where(Order.status == "paid")),
        "paid_orders": n(select(func.count(Order.id)).where(Order.status == "paid")),
    }


@router.get("/admin/users")
def users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [{"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "is_active": u.is_active}
            for u in db.scalars(select(User).order_by(User.id.desc()).limit(200))]


@router.patch("/admin/users/{user_id}")
def set_user_active(user_id: int, active: bool, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id:
        raise HTTPException(409, "You cannot deactivate yourself")
    u.is_active = active
    db.commit()
    return {"id": u.id, "is_active": u.is_active}


@router.patch("/admin/companies/{company_id}/verify")
def verify_company(company_id: int, verified: bool = True, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    c = db.get(Company, company_id)
    if not c:
        raise HTTPException(404, "Company not found")
    c.is_verified = verified
    for m in db.scalars(select(CompanyMember).where(CompanyMember.company_id == c.id)):
        notify(db, m.user_id, "company", "Company verification", f"{c.name} is now {'verified' if verified else 'unverified'}.")
    db.commit()
    return {"id": c.id, "is_verified": c.is_verified}


@router.patch("/admin/jobs/{job_id}/flag")
def flag_job(job_id: int, flagged: bool = True, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    j = db.get(Job, job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    j.is_flagged = flagged
    db.commit()
    return {"id": j.id, "is_flagged": j.is_flagged}


@router.get("/admin/reports")
def reports(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [{"id": r.id, "target_type": r.target_type, "target_id": r.target_id, "reason": r.reason, "status": r.status, "created_at": r.created_at}
            for r in db.scalars(select(Report).order_by(Report.created_at.desc()).limit(200))]


@router.patch("/admin/reports/{report_id}")
def resolve_report(report_id: int, status: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    if status not in {"resolved", "dismissed", "open"}:
        raise HTTPException(422, "Invalid status")
    r = db.get(Report, report_id)
    if not r:
        raise HTTPException(404, "Report not found")
    r.status = status
    db.commit()
    return {"id": r.id, "status": r.status}


@router.get("/recruiter/analytics")
def recruiter_analytics(db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
    jobs = db.scalars(select(Job).where(Job.company_id.in_(ids or {0}))).all()
    job_ids = [j.id for j in jobs] or [0]
    apps = db.scalars(select(Application).where(Application.job_id.in_(job_ids))).all()
    by_stage = {s.value: sum(1 for a in apps if a.stage == s) for s in Stage}
    scores = [a.ats_score for a in apps if a.ats_score is not None]
    return {
        "jobs": len(jobs), "applications": len(apps), "by_stage": by_stage,
        "avg_ats_score": round(sum(scores) / len(scores), 1) if scores else None,
        "per_job": [{"job_id": j.id, "title": j.title, "applicants": sum(1 for a in apps if a.job_id == j.id)} for j in jobs],
    }


@router.get("/recruiter/jobs")
def recruiter_jobs(db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    from .jobs import job_out

    ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
    stmt = select(Job).where(Job.company_id.in_(ids or {0})).order_by(Job.created_at.desc())
    return [job_out(db, j, user) for j in db.scalars(stmt)]


# ---------------- company badges ----------------
@router.get("/admin/badges")
def badge_catalog(_: User = Depends(require_admin)):
    return [{"code": k, "label": v[0], "description": v[1], "color": v[2], "awardable": v[3]} for k, v in CATALOG.items()]


@router.put("/admin/companies/{company_id}/badges/{code}", status_code=201)
def award_badge(company_id: int, code: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Only recognition badges can be awarded by hand; verified / actively hiring / pro employer are automatic."""
    c = db.get(Company, company_id)
    if not c:
        raise HTTPException(404, "Company not found")
    if code not in ADMIN_AWARDABLE:
        raise HTTPException(422, f"Awardable badges: {', '.join(sorted(ADMIN_AWARDABLE))}")
    if not db.scalar(select(CompanyBadge.id).where(CompanyBadge.company_id == c.id, CompanyBadge.code == code)):
        db.add(CompanyBadge(company_id=c.id, code=code, awarded_by=admin.id))
        for m in db.scalars(select(CompanyMember).where(CompanyMember.company_id == c.id)):
            notify(db, m.user_id, "company", f"{c.name} earned a badge", f"Hire Spark awarded your company the \"{CATALOG[code][0]}\" badge.", link=f"/companies/{c.id}")
        db.commit()
    return {"company_id": c.id, "code": code}


@router.delete("/admin/companies/{company_id}/badges/{code}", status_code=204)
def revoke_badge(company_id: int, code: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    b = db.scalar(select(CompanyBadge).where(CompanyBadge.company_id == company_id, CompanyBadge.code == code))
    if not b:
        raise HTTPException(404, "Badge not awarded")
    db.delete(b)
    db.commit()
