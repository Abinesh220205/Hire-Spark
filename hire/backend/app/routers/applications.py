from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_recruiter, require_seeker
from ..models import (
    STAGE_ORDER, Application, ApplicationStatusHistory, CompanyMember, Interview,
    InterviewFeedback, Job, Resume, Role, SavedJob, Stage, User,
)
from ..schemas import StatusUpdate
from ..services.windows import apply_status
from ..services.ats import check_eligibility, score_resume
from ..services.notifier import notify
from .jobs import job_out

router = APIRouter(tags=["applications", "ats"])

STAGE_LABELS = {
    Stage.submitted: "Application Submitted", Stage.resume_screening: "Resume Screening",
    Stage.aptitude: "Aptitude Assessment", Stage.technical: "Technical Assessment",
    Stage.ai_interview: "AI Technical Interview", Stage.offer: "Offer Released",
    Stage.selected: "Selected", Stage.rejected: "Rejected",
}


class AnalyzeIn(BaseModel):
    job_id: int
    resume_id: int | None = None


class ApplyIn(BaseModel):
    job_id: int
    resume_id: int | None = None
    cover_note: str | None = None


def _resume_for(db: Session, user: User, resume_id: int | None) -> Resume:
    if resume_id:
        r = db.get(Resume, resume_id)
        if not r or r.user_id != user.id:
            raise HTTPException(404, "Resume not found")
        return r
    r = db.scalar(select(Resume).where(Resume.user_id == user.id, Resume.is_primary.is_(True)))
    if not r:
        raise HTTPException(400, "Upload a resume (PDF or DOCX) before applying")
    return r


def _analyze(db: Session, job: Job, resume: Resume) -> dict:
    return score_resume(
        resume.parsed or {}, job.title, job.description,
        [js.skill.name for js in job.skills], job.min_experience_years,
    )


def can_access_application(db: Session, user: User, app: Application) -> bool:
    if user.role == Role.admin or app.user_id == user.id:
        return True
    if user.role == Role.recruiter:
        ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
        return app.job.company_id in ids
    return False


def get_app_or_404(db: Session, user: User, application_id: int) -> Application:
    app = db.get(Application, application_id)
    # 404 (not 403) so we don't reveal that other people's applications exist
    if not app or not can_access_application(db, user, app):
        raise HTTPException(404, "Application not found")
    return app


def application_dict(db: Session, app: Application, include_candidate: bool = False) -> dict:
    d = {
        "id": app.id, "job_id": app.job_id, "stage": app.stage,
        "stage_label": STAGE_LABELS[app.stage], "ats_score": app.ats_score, "ats_result": app.ats_result,
        "recruiter_feedback": app.recruiter_feedback, "created_at": app.created_at, "updated_at": app.updated_at,
        "job": job_out(db, app.job),
        "history": [
            {"stage": h.stage, "label": STAGE_LABELS[h.stage], "note": h.note, "at": h.created_at}
            for h in app.history
        ],
    }
    if include_candidate:
        d["candidate"] = {"id": app.user.id, "full_name": app.user.full_name, "email": app.user.email}
        d["resume_id"] = app.resume_id
    return d


@router.post("/ats/analyze")
def analyze(data: AnalyzeIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    job = db.get(Job, data.job_id)
    if not job or not job.is_active:
        raise HTTPException(404, "Job not found")
    resume = _resume_for(db, user, data.resume_id)
    ok, problems = check_eligibility(resume.parsed or {}, job.min_experience_years)
    return {"eligible": ok, "problems": problems, "resume_id": resume.id, "result": _analyze(db, job, resume)}


@router.post("/applications", status_code=201)
def apply(data: ApplyIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    job = db.get(Job, data.job_id)
    if not job or not job.is_active or job.is_flagged:
        raise HTTPException(404, "Job not found")
    if db.scalar(select(Application.id).where(Application.job_id == job.id, Application.user_id == user.id)):
        raise HTTPException(409, "You have already applied to this job")
    window = apply_status(job.apply_start, job.apply_deadline)
    if window == "expired":
        raise HTTPException(409, f"Applications for this job closed on {job.apply_deadline:%d %b %Y}")
    if window == "upcoming":
        raise HTTPException(409, f"Applications open on {job.apply_start:%d %b %Y}")
    resume = _resume_for(db, user, data.resume_id)
    ok, problems = check_eligibility(resume.parsed or {}, job.min_experience_years)
    if not ok:
        raise HTTPException(422, {"message": "Not eligible to apply", "problems": problems})

    result = _analyze(db, job, resume)
    app = Application(
        job_id=job.id, user_id=user.id, resume_id=resume.id, stage=Stage.submitted,
        ats_result=result, ats_score=result["overall"], cover_note=data.cover_note,
    )
    db.add(app)
    db.flush()
    db.add(ApplicationStatusHistory(application_id=app.id, stage=Stage.submitted, note="Application submitted", changed_by=user.id))
    notify(db, user.id, "application", "Application submitted", f"You applied to {job.title} at {job.company.name}.", email=True, link="/applications")
    if job.posted_by:
        notify(db, job.posted_by, "application", "New applicant", f"{user.full_name} applied for {job.title} (ATS {result['overall']}%).", link="/recruiter")
    # a saved job that is now applied to no longer needs to be saved
    db.query(SavedJob).filter(SavedJob.job_id == job.id, SavedJob.user_id == user.id).delete()
    db.commit()
    db.refresh(app)
    return application_dict(db, app)


@router.get("/applications/me")
def my_applications(db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    apps = db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.created_at.desc())).all()
    return [application_dict(db, a) for a in apps]


@router.get("/applications/dashboard/me")
def dashboard(db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    apps = db.scalars(select(Application).where(Application.user_id == user.id)).all()
    count = lambda *stages: sum(1 for a in apps if a.stage in stages)
    interviews = db.scalar(
        select(func.count(Interview.id)).join(Application, Application.id == Interview.application_id)
        .where(Application.user_id == user.id)
    ) or 0
    return {
        "total": len(apps),
        "under_review": count(Stage.submitted, Stage.resume_screening),
        "assessments_pending": count(Stage.aptitude, Stage.technical),
        "interviews": max(interviews, count(Stage.ai_interview)),
        "shortlisted": count(Stage.offer, Stage.selected, Stage.ai_interview),
        "rejected": count(Stage.rejected),
        "saved_jobs": db.scalar(select(func.count(SavedJob.id)).where(SavedJob.user_id == user.id)) or 0,
        "by_stage": {s.value: count(s) for s in Stage},
    }


@router.get("/applications/job/{job_id}")
def applicants_for_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
    if user.role != Role.admin and job.company_id not in ids:
        raise HTTPException(403, "Not your company's job")
    apps = db.scalars(
        select(Application).where(Application.job_id == job_id).order_by(Application.ats_score.desc())
    ).all()
    return [application_dict(db, a, include_candidate=True) for a in apps]


@router.get("/applications/{application_id}")
def get_application(application_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    app = get_app_or_404(db, user, application_id)
    return application_dict(db, app, include_candidate=app.user_id != user.id)


@router.get("/ats/results/{application_id}")
def ats_result(application_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    app = get_app_or_404(db, user, application_id)
    return {"application_id": app.id, "ats_score": app.ats_score, "result": app.ats_result}


@router.get("/applications/{application_id}/resume")
def application_resume(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    from .users import resume_response

    app = get_app_or_404(db, user, application_id)
    resume = db.get(Resume, app.resume_id) if app.resume_id else None
    if not resume:
        raise HTTPException(404, "Resume not found")
    return resume_response(resume)


FINAL_STAGES = {Stage.offer, Stage.selected}


@router.patch("/applications/{application_id}/status")
def update_status(
    application_id: int, data: StatusUpdate, db: Session = Depends(get_db),
    user: User = Depends(require_recruiter),
):
    app = get_app_or_404(db, user, application_id)
    if app.stage in (Stage.selected, Stage.rejected) and user.role != Role.admin:
        raise HTTPException(409, "This application already has a final decision")

    # Human-in-the-loop rule: an AI interview must be reviewed by a recruiter before an offer/selection.
    if data.stage in FINAL_STAGES:
        interview = db.scalar(select(Interview).where(Interview.application_id == app.id))
        if interview is not None:
            reviewed = db.scalar(select(InterviewFeedback.id).where(InterviewFeedback.interview_id == interview.id))
            if not reviewed:
                raise HTTPException(409, "Review the AI interview report and submit recruiter feedback before making an offer")
        elif app.stage not in (Stage.ai_interview, Stage.offer):
            raise HTTPException(409, "Candidate has not completed the AI interview stage")

    if data.stage == Stage.rejected and not (data.note and data.note.strip()):
        raise HTTPException(422, "Provide feedback when rejecting a candidate")

    app.stage = data.stage
    if data.note:
        app.recruiter_feedback = data.note
    db.add(ApplicationStatusHistory(application_id=app.id, stage=data.stage, note=data.note, changed_by=user.id))
    notify(
        db, app.user_id, "status", f"Application update: {STAGE_LABELS[data.stage]}",
        f"Your application for {app.job.title} moved to {STAGE_LABELS[data.stage]}." + (f" Recruiter note: {data.note}" if data.note else ""),
        email=True,
    )
    if data.stage == Stage.selected:
        from ..services.rounds import congratulate

        congratulate(db, app, user)  # company sends the congratulation message in chat
    db.commit()
    db.refresh(app)
    return application_dict(db, app, include_candidate=True)
