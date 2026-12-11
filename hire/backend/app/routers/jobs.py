from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import get_current_user, require_recruiter
from ..models import (
    Application, Company, CompanyFollow, CompanyMember, EmploymentType, ExperienceLevel, Job,
    JobSkill, Role, SavedJob, Skill, Stage, User, UserSkill, WorkMode,
)
from ..services.windows import apply_status
from ..schemas import CompanyIn, CompanyOut, JobIn, JobOut, JobPage
from ..services import embeddings
from ..services.company import company_card
from ..services.notifier import notify

router = APIRouter(tags=["jobs"])


def _skill(db: Session, name: str) -> Skill:
    s = db.scalar(select(Skill).where(func.lower(Skill.name) == name.strip().lower()))
    if not s:
        s = Skill(name=name.strip())
        db.add(s)
        db.flush()
    return s


def job_out(db: Session, job: Job, user: User | None = None) -> JobOut:
    saved = bool(user and db.scalar(select(SavedJob.id).where(SavedJob.job_id == job.id, SavedJob.user_id == user.id)))
    applicants = db.scalar(select(func.count(Application.id)).where(Application.job_id == job.id)) or 0
    out = JobOut.model_validate(job)
    out.skills = [js.skill.name for js in job.skills]
    out.saved = saved
    out.applicants = applicants
    out.apply_status = apply_status(job.apply_start, job.apply_deadline)
    selected = db.scalar(select(func.count(Application.id)).where(Application.job_id == job.id, Application.stage == Stage.selected)) or 0
    out.vacancies_left = max(0, (job.vacancies or 1) - selected)
    return out


def _recruiter_company_ids(db: Session, user: User) -> set[int]:
    return set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))


@router.get("/jobs", response_model=JobPage)
def list_jobs(
    q: str | None = None,
    company: str | None = None,
    industry: str | None = None,
    location: str | None = None,
    work_mode: WorkMode | None = None,
    experience_level: ExperienceLevel | None = None,
    employment_type: EmploymentType | None = None,
    salary_min: int | None = None,
    salary_max: int | None = None,
    skills: str | None = Query(None, description="comma separated"),
    posted_within_days: int | None = None,
    hide_expired: bool = False,
    sort: str = Query("newest", pattern="^(newest|salary_high|salary_low|relevance)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Job).join(Company).where(Job.is_active.is_(True), Job.is_flagged.is_(False))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Job.title).like(like), func.lower(Job.description).like(like)))
    if company:
        stmt = stmt.where(func.lower(Company.name).like(f"%{company.lower()}%"))
    if industry:
        stmt = stmt.where(func.lower(Company.industry) == industry.lower())
    if location:
        stmt = stmt.where(func.lower(Job.location).like(f"%{location.lower()}%"))
    if hide_expired:
        stmt = stmt.where(or_(Job.apply_deadline.is_(None), Job.apply_deadline >= datetime.now(timezone.utc)))
    if work_mode:
        stmt = stmt.where(Job.work_mode == work_mode)
    if experience_level:
        stmt = stmt.where(Job.experience_level == experience_level)
    if employment_type:
        stmt = stmt.where(Job.employment_type == employment_type)
    if salary_min is not None:
        stmt = stmt.where(Job.salary_max >= salary_min)
    if salary_max is not None:
        stmt = stmt.where(Job.salary_min <= salary_max)
    if posted_within_days:
        stmt = stmt.where(Job.created_at >= datetime.now(timezone.utc) - timedelta(days=posted_within_days))
    if skills:
        for name in [s.strip().lower() for s in skills.split(",") if s.strip()]:
            stmt = stmt.where(
                Job.id.in_(
                    select(JobSkill.job_id).join(Skill).where(func.lower(Skill.name) == name)
                )
            )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        "newest": Job.created_at.desc(),
        "relevance": Job.created_at.desc(),
        "salary_high": Job.salary_max.desc().nulls_last(),
        "salary_low": Job.salary_min.asc().nulls_last(),
    }[sort]
    rows = db.scalars(
        stmt.options(selectinload(Job.skills).selectinload(JobSkill.skill), selectinload(Job.company))
        .order_by(order, Job.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return JobPage(items=[job_out(db, j, user) for j in rows], total=total, page=page, page_size=page_size)


@router.get("/jobs/saved/me", response_model=list[JobOut])
def saved_jobs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    jobs = db.scalars(select(Job).join(SavedJob, SavedJob.job_id == Job.id).where(SavedJob.user_id == user.id)).all()
    return [job_out(db, j, user) for j in jobs]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = db.get(Job, job_id)
    if not job or (job.is_flagged and user.role != Role.admin):
        raise HTTPException(404, "Job not found")
    return job_out(db, job, user)


def _check_company_access(db: Session, user: User, company_id: int) -> None:
    if user.role != Role.admin and company_id not in _recruiter_company_ids(db, user):
        raise HTTPException(403, "You can only manage jobs for your own company")


@router.post("/jobs", response_model=JobOut, status_code=201)
def create_job(data: JobIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    ids = _recruiter_company_ids(db, user)
    company_id = data.company_id or (next(iter(ids)) if ids else None)
    if not company_id:
        raise HTTPException(422, "Recruiter must belong to a company")
    _check_company_access(db, user, company_id)
    if data.salary_min and data.salary_max and data.salary_min > data.salary_max:
        raise HTTPException(422, "salary_min cannot exceed salary_max")
    from ..config import get_settings
    from ..services import billing

    active = db.scalar(select(func.count(Job.id)).where(Job.company_id == company_id, Job.is_active.is_(True))) or 0
    if active >= get_settings().free_job_limit and not billing.company_has_plan(db, company_id):
        raise HTTPException(402, f"Free companies can have {get_settings().free_job_limit} active jobs. Choose a hiring plan at /billing to post more.")
    job = Job(
        company_id=company_id, posted_by=user.id,
        **data.model_dump(exclude={"skills", "company_id"}),
    )
    db.add(job)
    db.flush()
    for name in {s.strip() for s in data.skills if s.strip()}:
        db.add(JobSkill(job_id=job.id, skill_id=_skill(db, name).id))
    db.commit()
    db.refresh(job)
    _send_job_alerts(db, job)
    db.commit()
    return job_out(db, job, user)


def _send_job_alerts(db: Session, job: Job, limit: int = 100) -> int:
    """Notify company followers and seekers whose skills match at least half of the requirements."""
    req = {js.skill.name.lower() for js in job.skills}
    targets = set(db.scalars(select(CompanyFollow.user_id).where(CompanyFollow.company_id == job.company_id)))
    if req:
        rows = db.execute(select(UserSkill.user_id, Skill.name).join(Skill, Skill.id == UserSkill.skill_id)).all()
        have: dict[int, set[str]] = {}
        for uid, name in rows:
            have.setdefault(uid, set()).add(name.lower())
        targets |= {uid for uid, sk in have.items() if len(sk & req) / len(req) >= 0.5}
    targets.discard(job.posted_by)
    sent = 0
    for uid in list(targets)[:limit]:
        u = db.get(User, uid)
        if u and u.role == Role.job_seeker and u.is_active:
            notify(db, uid, "job_alert", "New job for you", f"{job.title} at {job.company.name} ({job.location}) matches your profile.", link=f"/jobs/{job.id}")
            sent += 1
    return sent


@router.put("/jobs/{job_id}", response_model=JobOut)
def update_job(job_id: int, data: JobIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    _check_company_access(db, user, job.company_id)
    for k, v in data.model_dump(exclude={"skills", "company_id"}).items():
        setattr(job, k, v)
    db.query(JobSkill).filter(JobSkill.job_id == job.id).delete()
    for name in {s.strip() for s in data.skills if s.strip()}:
        db.add(JobSkill(job_id=job.id, skill_id=_skill(db, name).id))
    db.commit()
    db.refresh(job)
    return job_out(db, job, user)


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    _check_company_access(db, user, job.company_id)
    db.delete(job)
    db.commit()


@router.post("/jobs/{job_id}/save", status_code=200)
def toggle_save(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.get(Job, job_id):
        raise HTTPException(404, "Job not found")
    existing = db.scalar(select(SavedJob).where(SavedJob.job_id == job_id, SavedJob.user_id == user.id))
    if existing:
        db.delete(existing)
        db.commit()
        return {"saved": False}
    db.add(SavedJob(job_id=job_id, user_id=user.id))
    db.commit()
    return {"saved": True}


@router.get("/jobs/recommended/me")
def recommended(db: Session = Depends(get_db), user: User = Depends(get_current_user), limit: int = 6):
    """Embedding similarity (profile + resume text vs job text) blended with skill overlap."""
    from ..models import Resume

    mine = {n.lower() for n in db.scalars(
        select(Skill.name).join(UserSkill, UserSkill.skill_id == Skill.id).where(UserSkill.user_id == user.id)
    )}
    resume = db.scalar(select(Resume).where(Resume.user_id == user.id, Resume.is_primary.is_(True)))
    prof = user.profile
    profile_text = " ".join([
        " ".join(sorted(mine)) * 3, (prof.headline or "") if prof else "", (prof.about or "") if prof else "",
        (resume.text_content or "")[:4000] if resume else "",
    ])
    jobs = db.scalars(select(Job).where(Job.is_active.is_(True), Job.is_flagged.is_(False))
                      .options(selectinload(Job.skills).selectinload(JobSkill.skill)).limit(500)).all()
    cands = [{"job": j, "skills": {js.skill.name.lower() for js in j.skills},
              "text": f"{j.title} {j.title} {' '.join(js.skill.name for js in j.skills)} {j.description}"} for j in jobs]
    ranked = embeddings.rank_jobs(profile_text, mine, cands)[:limit]
    return [{**job_out(db, c["job"], user).model_dump(mode="json"), "match_pct": round(score * 100)} for score, c in ranked]


# ---------------- companies ----------------
@router.get("/companies")
def list_companies(q: str | None = None, industry: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Company).order_by(Company.is_platform.desc(), Company.name)
    if q:
        stmt = stmt.where(func.lower(Company.name).like(f"%{q.lower()}%"))
    if industry:
        stmt = stmt.where(func.lower(Company.industry) == industry.lower())
    return [{**company_card(db, c, user.id), "description": c.description, "employee_count": c.employee_count, "is_sample": c.is_sample}
            for c in db.scalars(stmt.limit(100))]


@router.get("/companies/{company_id}")
def get_company(company_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Company page: organisation information only (about, facts, culture, benefits, badges, open roles, posts)."""
    c = db.get(Company, company_id)
    if not c:
        raise HTTPException(404, "Company not found")
    openings = db.scalars(select(Job).where(Job.company_id == c.id, Job.is_active.is_(True), Job.is_flagged.is_(False)).order_by(Job.created_at.desc())).all()
    card = company_card(db, c, user.id)
    member_ids = list(db.scalars(select(CompanyMember.user_id).where(CompanyMember.company_id == c.id)))
    from ..models import Post
    from .social import post_dict

    posts = db.scalars(select(Post).where(Post.author_id.in_(member_ids or [0]), Post.repost_of.is_(None)).order_by(Post.created_at.desc()).limit(10)).all()
    return {
        "company": CompanyOut.model_validate(c), "openings": [job_out(db, j, user) for j in openings],
        "following": card["following"], "followers": card["followers"], "badges": card["badges"], "open_jobs": card["open_jobs"],
        "posts": [post_dict(db, p, user) for p in posts], "can_edit": user.role == Role.admin or c.id in _recruiter_company_ids(db, user),
    }


@router.post("/companies/{company_id}/follow")
def toggle_follow(company_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.get(Company, company_id):
        raise HTTPException(404, "Company not found")
    ex = db.scalar(select(CompanyFollow).where(CompanyFollow.company_id == company_id, CompanyFollow.user_id == user.id))
    if ex:
        db.delete(ex)
        db.commit()
        return {"following": False}
    db.add(CompanyFollow(company_id=company_id, user_id=user.id))
    db.commit()
    return {"following": True}


async def _company_image(company_id: int, file, user: User, db: Session, field: str) -> dict:
    from .users import save_image

    _check_company_access(db, user, company_id)
    c = db.get(Company, company_id)
    if not c:
        raise HTTPException(404, "Company not found")
    setattr(c, field, save_image(await file.read()))
    db.commit()
    return {field: getattr(c, field)}


@router.post("/companies/{company_id}/logo")
async def upload_company_logo(company_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    return await _company_image(company_id, file, user, db, "logo_url")


@router.post("/companies/{company_id}/cover")
async def upload_company_cover(company_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    return await _company_image(company_id, file, user, db, "cover_url")


@router.put("/companies/{company_id}", response_model=CompanyOut)
def update_company(company_id: int, data: CompanyIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    _check_company_access(db, user, company_id)
    c = db.get(Company, company_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return c
