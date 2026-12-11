"""Courses, career guidance and the resume maker."""
import io
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import (CareerGuide, CareerReport, Course, CourseEnrollment, CourseSubmission, Education, Experience, Job, ResumeDoc, Role,
                      User, UserSkill)
from ..services.notifier import notify
from ..services import billing

router = APIRouter(tags=["learning"])
ALL_TEMPLATES = ["classic", "modern", "compact", "executive", "elegant", "creative", "minimal", "tech"]
TEMPLATE_RE = "^(" + "|".join(ALL_TEMPLATES) + ")$"


# ============================================================ courses
def _lessons(c: Course) -> list[str]:
    return [f"{mi}.{li}" for mi, m in enumerate(c.modules or []) for li, _ in enumerate(m.get("lessons", []))]


def is_enrolled(db: Session, course_id: int, user_id: int) -> bool:
    return db.scalar(select(CourseEnrollment.id).where(CourseEnrollment.course_id == course_id, CourseEnrollment.user_id == user_id)) is not None


def enroll(db: Session, course_id: int, user_id: int) -> CourseEnrollment:
    e = db.scalar(select(CourseEnrollment).where(CourseEnrollment.course_id == course_id, CourseEnrollment.user_id == user_id))
    if not e:
        e = CourseEnrollment(course_id=course_id, user_id=user_id, completed=[])
        db.add(e)
        db.flush()
    return e


def _card(c: Course, enr: CourseEnrollment | None = None) -> dict:
    total = len(_lessons(c))
    done = len([x for x in (enr.completed if enr else []) if x in set(_lessons(c))])
    return {"id": c.id, "title": c.title, "summary": c.summary, "category": c.category, "level": c.level, "instructor": c.instructor,
            "duration_hours": c.duration_hours, "price_paise": c.price_paise, "accent": c.accent, "lessons": total,
            "enrolled": enr is not None, "progress": round(100 * done / total) if total else 0}


@router.get("/courses")
def list_courses(q: str | None = Query(None, max_length=80), category: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Course).where(Course.is_published.is_(True))
    if q:
        stmt = stmt.where(Course.title.ilike(f"%{q}%") | Course.summary.ilike(f"%{q}%"))
    if category:
        stmt = stmt.where(Course.category == category)
    mine = {e.course_id: e for e in db.scalars(select(CourseEnrollment).where(CourseEnrollment.user_id == user.id))}
    cats = list(db.scalars(select(Course.category).where(Course.is_published.is_(True)).distinct().order_by(Course.category)))
    return {"courses": [_card(c, mine.get(c.id)) for c in db.scalars(stmt.order_by(Course.id))], "categories": cats}


@router.get("/courses/mine")
def my_courses(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(Course, CourseEnrollment).join(CourseEnrollment, CourseEnrollment.course_id == Course.id)
                      .where(CourseEnrollment.user_id == user.id).order_by(CourseEnrollment.id.desc())).all()
    return [_card(c, e) for c, e in rows]


@router.get("/courses/{course_id}")
def course_detail(course_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Course, course_id)
    if not c or (not c.is_published and user.role != Role.admin):
        raise HTTPException(404, "Course not found")
    enr = db.scalar(select(CourseEnrollment).where(CourseEnrollment.course_id == c.id, CourseEnrollment.user_id == user.id))
    unlocked = enr is not None or user.role == Role.admin
    subs = {x.module_index: x for x in db.scalars(select(CourseSubmission).where(CourseSubmission.course_id == c.id, CourseSubmission.user_id == user.id))}
    mods = []
    for mi, m in enumerate(c.modules or []):
        open_mod = unlocked or mi == 0
        ex = m.get("exercise") or None
        mods.append({"index": mi, "title": m.get("title"), "video_url": m.get("video_url") if open_mod else None,
                     "exercise": ({"title": ex.get("title") or "Exercise", "instructions": ex.get("instructions", "")} if ex and open_mod else None),
                     "submission": _sub_view(subs[mi]) if mi in subs else None,
                     "lessons": [
            {"key": f"{mi}.{li}", "title": l.get("title"), "minutes": l.get("minutes", 5),
             "content": l.get("content") if unlocked or (mi == 0 and li == 0) else None,
             "video_url": l.get("video_url") if unlocked or (mi == 0 and li == 0) else None,
             "locked": not (unlocked or (mi == 0 and li == 0))}
            for li, l in enumerate(m.get("lessons", []))]})
    return {**_card(c, enr), "description": c.description, "modules": mods, "completed": enr.completed if enr else []}


def _sub_view(x: CourseSubmission) -> dict:
    return {"id": x.id, "module_index": x.module_index, "answer": x.answer, "file_url": x.file_url, "status": x.status, "score": x.score,
            "feedback": x.feedback, "submitted_at": x.updated_at}


class SubmitIn(BaseModel):
    answer: str = Field(min_length=3, max_length=8000)
    link: str | None = Field(None, max_length=500, pattern=r"^https?://\S+$")


@router.post("/courses/{course_id}/modules/{module_index}/submit", status_code=201)
def submit_exercise(course_id: int, module_index: int, data: SubmitIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """A student's work for a module exercise. It goes to the admin for review; resubmitting before review replaces it."""
    c = db.get(Course, course_id)
    if not c or not is_enrolled(db, course_id, user.id):
        raise HTTPException(403, "Enrol in this course to submit exercises")
    mods = c.modules or []
    if not 0 <= module_index < len(mods) or not mods[module_index].get("exercise"):
        raise HTTPException(404, "This module has no exercise")
    row = db.scalar(select(CourseSubmission).where(CourseSubmission.course_id == c.id, CourseSubmission.user_id == user.id, CourseSubmission.module_index == module_index))
    if row and row.status == "reviewed" and row.score is not None and row.score >= 50:
        raise HTTPException(409, "This exercise was already reviewed and passed")
    if row:
        row.answer, row.file_url, row.status, row.score, row.feedback = data.answer.strip(), data.link, "submitted", None, None
    else:
        row = CourseSubmission(course_id=c.id, user_id=user.id, module_index=module_index, answer=data.answer.strip(), file_url=data.link)
        db.add(row)
    db.flush()
    for admin_id in db.scalars(select(User.id).where(User.role == Role.admin, User.is_active.is_(True)).limit(20)):
        notify(db, admin_id, "course", "New exercise submission", f"{user.full_name} submitted '{mods[module_index].get('title')}' in {c.title}.", link="/admin")
    db.commit()
    return _sub_view(row)


class ReviewIn(BaseModel):
    score: int = Field(ge=0, le=100)
    feedback: str = Field(min_length=2, max_length=3000)


@router.get("/admin/submissions")
def admin_submissions(status: str | None = Query(None, pattern="^(submitted|reviewed)$"), course_id: int | None = None,
                      db: Session = Depends(get_db), _: User = Depends(require_admin)):
    stmt = select(CourseSubmission).order_by(CourseSubmission.updated_at.desc()).limit(300)
    if status:
        stmt = stmt.where(CourseSubmission.status == status)
    if course_id:
        stmt = stmt.where(CourseSubmission.course_id == course_id)
    out = []
    for x in db.scalars(stmt):
        mods = x.course.modules or []
        out.append({**_sub_view(x), "course_id": x.course_id, "course": x.course.title, "student": x.user.full_name, "student_email": x.user.email,
                    "module": mods[x.module_index].get("title") if x.module_index < len(mods) else None,
                    "exercise": ((mods[x.module_index].get("exercise") or {}).get("instructions") if x.module_index < len(mods) else None)})
    return out


@router.put("/admin/submissions/{sid}")
def admin_review(sid: int, data: ReviewIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    x = db.get(CourseSubmission, sid)
    if not x:
        raise HTTPException(404, "Submission not found")
    x.score, x.feedback, x.status, x.reviewed_by = data.score, data.feedback.strip(), "reviewed", admin.id
    notify(db, x.user_id, "course", "Your exercise was reviewed", f"{x.course.title}: score {data.score}/100. {data.feedback.strip()[:200]}", email=True, link=f"/courses/{x.course_id}")
    db.commit()
    return _sub_view(x)


@router.post("/courses/{course_id}/enroll", status_code=201)
def enroll_free(course_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Free courses only; paid courses are bought through /billing/checkout with product_code 'course:<id>'."""
    c = db.get(Course, course_id)
    if not c or not c.is_published:
        raise HTTPException(404, "Course not found")
    if user.role != Role.job_seeker:
        raise HTTPException(403, "Courses are for job seekers")
    if c.price_paise > 0 and not is_enrolled(db, c.id, user.id):
        raise HTTPException(402, "This course is paid. Please complete the payment first.")
    enroll(db, c.id, user.id)
    db.commit()
    return {"enrolled": True}


class ProgressIn(BaseModel):
    lesson: str = Field(pattern=r"^\d{1,3}\.\d{1,3}$")
    done: bool = True


@router.post("/courses/{course_id}/progress")
def progress(course_id: int, data: ProgressIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Course, course_id)
    enr = db.scalar(select(CourseEnrollment).where(CourseEnrollment.course_id == course_id, CourseEnrollment.user_id == user.id))
    if not c or not enr:
        raise HTTPException(404, "You are not enrolled in this course")
    if data.lesson not in _lessons(c):
        raise HTTPException(422, "Unknown lesson")
    cur = set(enr.completed or [])
    (cur.add if data.done else cur.discard)(data.lesson)
    enr.completed = sorted(cur)
    db.commit()
    return _card(c, enr)


class CourseIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    summary: str | None = Field(None, max_length=300)
    description: str | None = Field(None, max_length=5000)
    category: str = Field(min_length=2, max_length=40)
    level: str = Field("beginner", pattern="^(beginner|intermediate|advanced)$")
    instructor: str | None = Field(None, max_length=100)
    duration_hours: float = Field(1, ge=0, le=500)
    price_paise: int = Field(0, ge=0, le=100_000_00)
    modules: list[dict] = Field(default_factory=list, max_length=40)
    accent: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    is_published: bool = True


def _url(v) -> str | None:
    v = (str(v).strip() if v else "")
    if not v:
        return None
    if not (v.startswith("/files/") or v.startswith("https://") or v.startswith("http://")):
        raise HTTPException(422, "Video links must be an uploaded file or an https:// URL")
    return v[:500]


def clean_modules(mods: list[dict]) -> list[dict]:
    """Normalise what the admin editor sends: {title, video_url, exercise{title,instructions}, lessons[{title, content, minutes, video_url}]}."""
    out = []
    for m in mods[:40]:
        ex = m.get("exercise") or {}
        ins = str(ex.get("instructions") or "").strip()
        out.append({
            "title": str(m.get("title") or "Untitled module")[:160], "video_url": _url(m.get("video_url")),
            "exercise": {"title": str(ex.get("title") or "Exercise")[:160], "instructions": ins[:5000]} if ins else None,
            "lessons": [{"title": str(l.get("title") or "Lesson")[:160], "content": str(l.get("content") or "")[:20000],
                         "minutes": max(1, min(600, int(l.get("minutes") or 5))), "video_url": _url(l.get("video_url"))}
                        for l in (m.get("lessons") or [])[:60]]})
    return out


@router.get("/admin/courses/{course_id}")
def admin_course_full(course_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(404, "Course not found")
    return {"id": c.id, "title": c.title, "summary": c.summary, "description": c.description, "category": c.category, "level": c.level,
            "instructor": c.instructor, "duration_hours": c.duration_hours, "price_paise": c.price_paise, "accent": c.accent,
            "is_published": c.is_published, "modules": c.modules or []}


@router.get("/admin/courses")
def admin_courses(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    out = []
    for c in db.scalars(select(Course).order_by(Course.id)):
        n = db.scalar(select(func.count(CourseEnrollment.id)).where(CourseEnrollment.course_id == c.id)) or 0
        out.append({**_card(c), "is_published": c.is_published, "enrollments": n})
    return out


@router.post("/admin/courses", status_code=201)
def admin_create_course(data: CourseIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    c = Course(**{**data.model_dump(), "modules": clean_modules(data.modules)})
    db.add(c)
    db.commit()
    return _card(c)


@router.put("/admin/courses/{course_id}")
def admin_update_course(course_id: int, data: CourseIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(404, "Course not found")
    for k, v in {**data.model_dump(), "modules": clean_modules(data.modules)}.items():
        setattr(c, k, v)
    db.commit()
    return _card(c)


@router.delete("/admin/courses/{course_id}", status_code=204)
def admin_delete_course(course_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(404, "Course not found")
    db.delete(c)
    db.commit()


# ============================================================ career guidance
ROLES: dict[str, dict] = {
    "Backend Developer": {"skills": ["python", "sql", "rest", "docker", "git", "postgresql", "testing", "system design", "redis", "linux"], "category": "Engineering"},
    "Frontend Developer": {"skills": ["javascript", "typescript", "react", "html", "css", "git", "testing", "accessibility", "tailwind", "performance"], "category": "Engineering"},
    "Full Stack Developer": {"skills": ["javascript", "typescript", "react", "node", "sql", "rest", "docker", "git", "testing", "python"], "category": "Engineering"},
    "Data Analyst": {"skills": ["sql", "excel", "python", "statistics", "tableau", "power bi", "pandas", "data visualization", "communication"], "category": "Data"},
    "Data Scientist": {"skills": ["python", "statistics", "machine learning", "pandas", "sql", "scikit-learn", "deep learning", "data visualization", "mlops"], "category": "Data"},
    "DevOps Engineer": {"skills": ["linux", "docker", "kubernetes", "ci/cd", "terraform", "aws", "git", "monitoring", "python", "networking"], "category": "Engineering"},
    "QA Engineer": {"skills": ["testing", "selenium", "python", "sql", "api testing", "ci/cd", "git", "playwright", "communication"], "category": "Engineering"},
    "Product Manager": {"skills": ["communication", "roadmapping", "analytics", "sql", "user research", "agile", "stakeholder management", "prioritisation"], "category": "Product"},
    "UI/UX Designer": {"skills": ["figma", "user research", "prototyping", "design systems", "accessibility", "wireframing", "communication"], "category": "Design"},
}
EXP_STEPS = {"fresher": "Build 2-3 portfolio projects and get 1 internship or open-source contribution.",
             "junior": "Own a feature end to end and write up the impact with numbers.",
             "mid": "Lead a project or mentor a junior; show design decisions and trade-offs.",
             "senior": "Show organisation-level impact: architecture, hiring, mentoring."}


class CareerIn(BaseModel):
    target_role: str = Field(min_length=2, max_length=120)


def _user_skills(db: Session, uid: int) -> set[str]:
    return {us.skill.name.lower() for us in db.scalars(select(UserSkill).where(UserSkill.user_id == uid))}


def build_report(db: Session, user: User, role_name: str) -> dict:
    key = next((r for r in ROLES if r.lower() == role_name.strip().lower()), None)
    if key is None:  # fuzzy: any word overlap
        words = set(re.findall(r"[a-z]+", role_name.lower()))
        key = max(ROLES, key=lambda r: len(words & set(re.findall(r"[a-z]+", r.lower()))))
        if not words & set(re.findall(r"[a-z]+", key.lower())):
            key = None
    mine = _user_skills(db, user.id)
    if key:
        need = ROLES[key]["skills"]
        have = [s for s in need if s in mine]
        gap = [s for s in need if s not in mine]
        cat = ROLES[key]["category"]
    else:  # unknown role: use skills from live jobs with a similar title
        jobs = db.scalars(select(Job).where(Job.is_active.is_(True), Job.title.ilike(f"%{role_name.strip()}%")).limit(30)).all()
        freq: dict[str, int] = {}
        for j in jobs:
            for js in j.skills:
                n = js.skill.name.lower()
                freq[n] = freq.get(n, 0) + 1
        need = [s for s, _ in sorted(freq.items(), key=lambda x: -x[1])[:10]]
        have, gap, cat = [s for s in need if s in mine], [s for s in need if s not in mine], None
    match = round(100 * len(have) / len(need)) if need else 0
    prof = user.profile
    exp_count = db.scalar(select(func.count(Experience.id)).where(Experience.user_id == user.id)) or 0
    level = "fresher" if exp_count == 0 else "junior" if exp_count == 1 else "mid"
    # matching live jobs and courses
    jobs = db.scalars(select(Job).where(Job.is_active.is_(True), Job.title.ilike(f"%{role_name.strip().split()[0]}%")).limit(5)).all()
    courses = []
    for c in db.scalars(select(Course).where(Course.is_published.is_(True))):
        blob = f"{c.title} {c.summary or ''} {c.category}".lower()
        hit = [g for g in gap if g in blob]
        if hit or (cat and c.category.lower() == cat.lower()):
            courses.append({"id": c.id, "title": c.title, "price_paise": c.price_paise, "covers": hit})
    plan = []
    chunks = [gap[i:i + 3] for i in range(0, len(gap), 3)] or [[]]
    for i, ch in enumerate(chunks[:3]):
        plan.append({"phase": f"Days {i * 30 + 1}-{i * 30 + 30}", "focus": ", ".join(ch) if ch else "Polish and apply",
                     "actions": ([f"Learn {s} through a small project" for s in ch] or ["Tailor your resume to each role"]) + ["Publish what you build on GitHub / your profile"]})
    if not gap:
        plan = [{"phase": "Days 1-30", "focus": "Apply and interview", "actions": ["Apply to 5 roles a week", "Practise mock interviews on Hire Spark"]}]
    return {"target_role": key or role_name.strip(), "match_percent": match, "level": level, "have": have, "gap": gap, "required": need,
            "advice": [EXP_STEPS[level], "Add a headline stating the target role and keep Open to work on." if not (prof and prof.open_to_work) else "Your profile is open to work: keep it fresh.",
                       "Add quantified bullet points (%, time saved, users) to every experience."],
            "plan": plan, "jobs": [{"id": j.id, "title": j.title} for j in jobs], "courses": courses[:5], "generated_at": datetime.now(timezone.utc).isoformat()}


@router.get("/career/roles")
def career_roles(_: User = Depends(get_current_user)):
    return sorted(ROLES)


@router.get("/career/status")
def career_status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.scalar(select(func.count(CareerReport.id)).where(CareerReport.user_id == user.id)) or 0
    pro = billing.has(db, "career_pro", user_id=user.id)
    return {"pro": pro, "reports_used": n, "free_reports": 1, "can_generate": pro or n < 1}


@router.post("/career/report", status_code=201)
def career_generate(data: CareerIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role != Role.job_seeker:
        raise HTTPException(403, "Career guidance is for job seekers")
    n = db.scalar(select(func.count(CareerReport.id)).where(CareerReport.user_id == user.id)) or 0
    if n >= 1 and not billing.has(db, "career_pro", user_id=user.id):
        raise HTTPException(402, "Your free report is used. Upgrade to Career Pro for unlimited reports.")
    rep = build_report(db, user, data.target_role)
    row = CareerReport(user_id=user.id, target_role=rep["target_role"], report=rep)
    db.add(row)
    db.commit()
    return {"id": row.id, **rep}


@router.get("/career/reports")
def career_reports(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [{"id": r.id, **r.report} for r in db.scalars(select(CareerReport).where(CareerReport.user_id == user.id).order_by(CareerReport.id.desc()).limit(20))]


# ---- career guides: the admin writes and films all of it
class GuideIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    category: str = Field("General", min_length=2, max_length=40)
    summary: str | None = Field(None, max_length=300)
    body: str | None = Field(None, max_length=20000)
    video_url: str | None = Field(None, max_length=500)
    thumbnail_url: str | None = Field(None, max_length=500)
    is_premium: bool = False
    is_published: bool = True


def _guide(g: CareerGuide, unlocked: bool, admin: bool = False) -> dict:
    d = {"id": g.id, "title": g.title, "category": g.category, "summary": g.summary, "thumbnail_url": g.thumbnail_url, "is_premium": g.is_premium,
         "locked": not unlocked, "has_video": bool(g.video_url), "created_at": g.created_at,
         "body": g.body if unlocked else None, "video_url": g.video_url if unlocked else None}
    if admin:
        d.update(video_url=g.video_url, body=g.body, is_published=g.is_published)
    return d


@router.get("/career/guides")
def list_guides(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pro = billing.has(db, "career_pro", user_id=user.id) or user.role == Role.admin
    rows = db.scalars(select(CareerGuide).where(CareerGuide.is_published.is_(True)).order_by(CareerGuide.id.desc())).all()
    return {"pro": pro, "guides": [{**_guide(g, pro or not g.is_premium), "body": None} for g in rows]}


@router.get("/career/guides/{gid}")
def get_guide(gid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g = db.get(CareerGuide, gid)
    if not g or (not g.is_published and user.role != Role.admin):
        raise HTTPException(404, "Guide not found")
    pro = billing.has(db, "career_pro", user_id=user.id) or user.role == Role.admin
    return _guide(g, pro or not g.is_premium)


@router.get("/admin/career/guides")
def admin_guides(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [_guide(g, True, True) for g in db.scalars(select(CareerGuide).order_by(CareerGuide.id.desc()))]


@router.post("/admin/career/guides", status_code=201)
def admin_create_guide(data: GuideIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    g = CareerGuide(**{**data.model_dump(), "video_url": _url(data.video_url), "thumbnail_url": _url(data.thumbnail_url)})
    db.add(g)
    db.commit()
    return _guide(g, True, True)


@router.put("/admin/career/guides/{gid}")
def admin_update_guide(gid: int, data: GuideIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    g = db.get(CareerGuide, gid)
    if not g:
        raise HTTPException(404, "Guide not found")
    for k, v in {**data.model_dump(), "video_url": _url(data.video_url), "thumbnail_url": _url(data.thumbnail_url)}.items():
        setattr(g, k, v)
    db.commit()
    return _guide(g, True, True)


@router.delete("/admin/career/guides/{gid}", status_code=204)
def admin_delete_guide(gid: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    g = db.get(CareerGuide, gid)
    if not g:
        raise HTTPException(404, "Guide not found")
    db.delete(g)
    db.commit()


# ============================================================ resume maker
class ResumeIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    template: str = Field("classic", pattern=TEMPLATE_RE)
    data: dict = Field(default_factory=dict)


def _resume_view(r: ResumeDoc) -> dict:
    return {"id": r.id, "title": r.title, "template": r.template, "data": r.data, "updated_at": r.updated_at}




@router.get("/resumes/prefill")
def resume_prefill(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Starting data for a new resume, taken from the person's profile."""
    p = user.profile
    edu = db.scalars(select(Education).where(Education.user_id == user.id).order_by(Education.end_year.desc())).all()
    exp = db.scalars(select(Experience).where(Experience.user_id == user.id).order_by(Experience.id.desc())).all()
    return {"name": user.full_name, "email": user.email, "phone": p.phone if p else None, "location": p.location if p else None,
            "headline": p.headline if p else None, "summary": p.about if p else None, "links": [x for x in (p.linkedin_url, p.github_url, p.portfolio_url) if x] if p else [],
            "skills": sorted(_user_skills(db, user.id)),
            "education": [{"institution": e.institution, "degree": e.degree, "field": e.field, "years": f"{e.start_year or ''}-{e.end_year or ''}",
                           "grade": (f"{e.score:g}%" if e.grade_type == "percentage" else f"{e.score:g}/{e.grade_max:g} CGPA") if e.score is not None else None} for e in edu],
            "experience": [{"company": x.company, "title": x.title, "period": f"{x.start_date or ''} - {x.end_date or 'Present'}", "description": x.description} for x in exp]}


@router.get("/resumes/access")
def resume_access(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"pro": billing.has(db, "resume_pro", user_id=user.id), "watermark_free": billing.has(db, "resume_pro", user_id=user.id), "templates": ALL_TEMPLATES}


@router.get("/resumes")
def list_resumes(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [_resume_view(r) for r in db.scalars(select(ResumeDoc).where(ResumeDoc.user_id == user.id).order_by(ResumeDoc.updated_at.desc()))]


@router.post("/resumes", status_code=201)
def create_resume(data: ResumeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if (db.scalar(select(func.count(ResumeDoc.id)).where(ResumeDoc.user_id == user.id)) or 0) >= 20:
        raise HTTPException(422, "You can keep up to 20 resumes")
    r = ResumeDoc(user_id=user.id, **data.model_dump())
    db.add(r)
    db.commit()
    return _resume_view(r)


def _own_resume(db: Session, rid: int, user: User) -> ResumeDoc:
    r = db.get(ResumeDoc, rid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Resume not found")
    return r


@router.get("/resumes/{rid}")
def get_resume(rid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _resume_view(_own_resume(db, rid, user))


@router.put("/resumes/{rid}")
def update_resume(rid: int, data: ResumeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = _own_resume(db, rid, user)
    r.title, r.template, r.data = data.title, data.template, data.data
    db.commit()
    return _resume_view(r)


@router.delete("/resumes/{rid}", status_code=204)
def delete_resume(rid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(_own_resume(db, rid, user))
    db.commit()


TEMPLATE_STYLES = {
    "classic": dict(accent="#111827", font="Helvetica", head="left"),
    "modern": dict(accent="#2563EB", font="Helvetica", head="band"),
    "compact": dict(accent="#047857", font="Helvetica", head="left", margin=14, base=9),
    "executive": dict(accent="#7C2D12", font="Times-Roman", head="center"),
    "elegant": dict(accent="#92400E", font="Times-Roman", head="center", rule=False, section_rule=True),
    "creative": dict(accent="#DB2777", font="Helvetica", head="band", section_rule=True),
    "minimal": dict(accent="#374151", font="Helvetica", head="left", rule=False, caps=False),
    "tech": dict(accent="#059669", font="Courier", head="left", base=9, section_rule=True),
}


def render_resume_pdf(template: str, d: dict, watermark: bool) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st = TEMPLATE_STYLES[template]
    accent, fam = st["accent"], st["font"]
    bold = {"Helvetica": "Helvetica-Bold", "Times-Roman": "Times-Bold", "Courier": "Courier-Bold"}[fam]
    margin, base = st.get("margin", 18), st.get("base", 10)
    esc = lambda s: re.sub(r"[<>&]", lambda m: {"<": "&lt;", ">": "&gt;", "&": "&amp;"}[m.group()], str(s or ""))
    centre = 1 if st["head"] == "center" else 0
    band = st["head"] == "band"
    h1 = ParagraphStyle("h1", fontName=bold, fontSize=22, textColor=colors.white if band else colors.HexColor(accent), leading=26, alignment=centre)
    sub = ParagraphStyle("sub", fontName=fam, fontSize=base, textColor=colors.HexColor("#E5E7EB") if band else colors.HexColor("#4B5563"), leading=base + 3, alignment=centre)
    h2 = ParagraphStyle("h2", fontName=st.get("h2font", bold), fontSize=base + 2, textColor=colors.HexColor(accent), spaceBefore=10, spaceAfter=2)
    body = ParagraphStyle("b", fontName=fam, fontSize=base, leading=base + 3.5)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=margin * mm, rightMargin=margin * mm, topMargin=margin * mm, bottomMargin=margin * mm, title=esc(d.get("name") or "Resume"))
    contact = " | ".join(esc(x) for x in [d.get("email"), d.get("phone"), d.get("location"), *(d.get("links") or [])] if x)
    head = [Paragraph(esc(d.get("name") or "Your Name"), h1)]
    if d.get("headline"):
        head.append(Paragraph(esc(d["headline"]), sub))
    if contact:
        head.append(Paragraph(contact, sub))
    s = []
    if band:
        t = Table([[head]], colWidths=[A4[0] - 2 * margin * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(accent)), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                               ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
        s += [t, Spacer(1, 4)]
    else:
        s += head
        if st.get("rule", True):
            s.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor(accent), spaceBefore=4, spaceAfter=2))

    def section(title):
        s.append(Paragraph(title.upper() if st.get("caps", True) else title, h2))
        if st.get("section_rule"):
            s.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#D1D5DB"), spaceAfter=3))

    if d.get("summary"):
        section("Summary")
        s.append(Paragraph(esc(d["summary"]), body))
    if d.get("experience"):
        section("Experience")
        for x in d["experience"][:15]:
            s.append(Paragraph(f"<b>{esc(x.get('title'))}</b>, {esc(x.get('company'))} <font color='#6B7280'>({esc(x.get('period'))})</font>", body))
            if x.get("description"):
                s.append(Paragraph(esc(x["description"]).replace("\n", "<br/>"), body))
            s.append(Spacer(1, 3))
    if d.get("education"):
        section("Education")
        for e in d["education"][:10]:
            s.append(Paragraph(f"<b>{esc(e.get('degree'))}</b> {esc(e.get('field'))}, {esc(e.get('institution'))} <font color='#6B7280'>{esc(e.get('years'))}</font>"
                               + (f" | {esc(e['grade'])}" if e.get("grade") else ""), body))
    if d.get("projects"):
        section("Projects")
        for p in d["projects"][:10]:
            s.append(Paragraph(f"<b>{esc(p.get('name'))}</b>: {esc(p.get('description'))}", body))
    if d.get("skills"):
        section("Skills")
        s.append(Paragraph(esc(", ".join(map(str, d["skills"]))), body))

    def mark(canvas, _doc):
        if watermark:
            canvas.saveState()
            canvas.setFont("Helvetica-Bold", 44)
            canvas.setFillColor(colors.Color(0, 0, 0, alpha=0.07))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "Made with Hire Spark")
            canvas.restoreState()

    doc.build(s, onFirstPage=mark, onLaterPages=mark)
    return buf.getvalue()


@router.get("/resumes/{rid}/pdf")
def resume_pdf(rid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = _own_resume(db, rid, user)
    pro = billing.has(db, "resume_pro", user_id=user.id)
    pdf = render_resume_pdf(r.template, r.data or {}, watermark=not pro)
    fn = re.sub(r"[^A-Za-z0-9_-]+", "_", r.title)[:50] or "resume"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fn}.pdf"'})
