from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import require_recruiter, require_seeker
from ..models import Application, CompanyMember, Interview, InterviewFeedback, InterviewQuestion, InterviewSlot, Role, Stage, User
from ..schemas import ViolationIn
from ..services import ai, windows
from ..services.notifier import notify
from .assessments import VIOLATION_KINDS

router = APIRouter(prefix="/interviews", tags=["interviews"])
settings = get_settings()


SECONDS_PER_QUESTION = 120
LATE_GRACE = 6  # seconds of network slack on top of the 2 minutes


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _seconds_left(iv: Interview) -> int:
    if not iv.question_started_at:
        return SECONDS_PER_QUESTION
    used = (datetime.now(timezone.utc) - _aware(iv.question_started_at)).total_seconds()
    return max(0, int(SECONDS_PER_QUESTION - used))


class AnswerIn(BaseModel):
    answer: str = Field(default="", max_length=6000)
    mode: str = "text"  # text | voice (voice is transcribed client-side)


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comments: str | None = None


def _own_app(db: Session, user: User, application_id: int) -> Application:
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(404, "Application not found")
    return app


def _skills(app: Application) -> list[str]:
    return [js.skill.name for js in app.job.skills]


def _view(iv: Interview) -> dict:
    answered = len(iv.transcript)
    return {
        "id": iv.id, "status": iv.status, "total_questions": len(iv.questions), "answered": answered,
        "current_question": iv.questions[answered] if iv.status == "in_progress" and answered < len(iv.questions) else None,
        "transcript": iv.transcript, "report": iv.report,
        "seconds_per_question": SECONDS_PER_QUESTION,
        "seconds_left": _seconds_left(iv) if iv.status == "in_progress" else 0,
    }


@router.post("/start/{application_id}")
def start(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    app = _own_app(db, user, application_id)
    iv = db.scalar(select(Interview).where(Interview.application_id == app.id))
    if iv:
        return _view(iv)
    if app.stage != Stage.ai_interview:
        raise HTTPException(409, "The AI interview is not unlocked for this application")
    why = windows.round_window_error(db, app.job_id, "ai_interview")
    if why:
        raise HTTPException(409, why)
    # exactly the questions the recruiter wrote for this job, in order - nothing is generated
    qs = [q.prompt for q in db.scalars(select(InterviewQuestion).where(InterviewQuestion.job_id == app.job_id)
                                       .order_by(InterviewQuestion.position, InterviewQuestion.id))]
    if not qs:
        raise HTTPException(409, "The recruiter has not added the interview questions yet. You will be notified when it is ready.")
    iv = Interview(application_id=app.id, questions=qs, transcript=[], violations=[], question_started_at=datetime.now(timezone.utc))
    db.add(iv)
    db.commit()
    db.refresh(iv)
    return _view(iv)


def _own_interview(db: Session, user: User, interview_id: int) -> tuple[Interview, Application]:
    iv = db.get(Interview, interview_id)
    app = db.get(Application, iv.application_id) if iv else None
    if not iv or app.user_id != user.id:
        raise HTTPException(404, "Interview not found")
    return iv, app


@router.post("/{interview_id}/answer")
def answer(interview_id: int, data: AnswerIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    iv, app = _own_interview(db, user, interview_id)
    if iv.status != "in_progress":
        raise HTTPException(409, "Interview already finished")
    idx = len(iv.transcript)
    if idx >= len(iv.questions):
        raise HTTPException(409, "All questions answered; finish the interview")
    q = iv.questions[idx]
    # each question has a hard 2-minute limit enforced here, not only in the browser
    expired = _seconds_left(iv) + LATE_GRACE <= 0 or (
        iv.question_started_at and (datetime.now(timezone.utc) - _aware(iv.question_started_at)).total_seconds() > SECONDS_PER_QUESTION + LATE_GRACE)
    text = "" if expired else data.answer.strip()
    if not text:
        scores = {"technical": 0, "communication": 0, "problem_solving": 0, "engine": "none",
                  "feedback": "Time ran out before an answer was given." if expired else "No answer was given."}
    else:
        scores = ai.evaluate_answer(q, text, _skills(app))
    iv.transcript = [*iv.transcript, {"q": q, "a": text, "mode": data.mode, "timed_out": bool(expired),
                                       "scores": {k: scores[k] for k in ("technical", "communication", "problem_solving")},
                                       "feedback": scores["feedback"], "engine": scores.get("engine")}]
    iv.question_started_at = datetime.now(timezone.utc)
    db.commit()
    return {"feedback": scores["feedback"], "scores": iv.transcript[-1]["scores"], **_view(iv)}


@router.post("/{interview_id}/finish")
def finish(interview_id: int, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    iv, app = _own_interview(db, user, interview_id)
    if iv.status == "completed":
        return _view(iv)
    iv.report = ai.build_report(iv.transcript)
    iv.status = "completed"
    if app.job.posted_by:
        notify(db, app.job.posted_by, "interview", "AI interview completed",
               f"{app.user.full_name} finished the AI interview for {app.job.title}. Review the report.", link="/recruiter")
    notify(db, app.user_id, "interview", "Interview submitted", "A recruiter will review your interview report.", link="/applications")
    db.commit()
    return _view(iv)


@router.post("/{interview_id}/violation")
def violation(interview_id: int, v: ViolationIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    iv, _ = _own_interview(db, user, interview_id)
    if v.kind not in VIOLATION_KINDS:
        raise HTTPException(422, "Unknown violation type")
    iv.violations = [*iv.violations, {"kind": v.kind, "detail": v.detail}]
    db.commit()
    return {"count": len(iv.violations), "max": settings.max_proctor_violations,
            "should_terminate": len(iv.violations) >= settings.max_proctor_violations}


# ---------------- recruiter side ----------------
def _recruiter_app(db: Session, user: User, application_id: int) -> Application:
    app = db.get(Application, application_id)
    if not app:
        raise HTTPException(404, "Application not found")
    if user.role != Role.admin:
        ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
        if app.job.company_id not in ids:
            raise HTTPException(404, "Application not found")
    return app


@router.get("/application/{application_id}")
def recruiter_view(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    app = _recruiter_app(db, user, application_id)
    iv = db.scalar(select(Interview).where(Interview.application_id == app.id))
    if not iv:
        raise HTTPException(404, "Interview not started")
    fb = db.scalars(select(InterviewFeedback).where(InterviewFeedback.interview_id == iv.id)).all()
    return {**_view(iv), "violations": iv.violations,
            "feedback": [{"rating": f.rating, "comments": f.comments, "reviewer_id": f.reviewer_id} for f in fb]}


@router.post("/application/{application_id}/feedback", status_code=201)
def recruiter_feedback(application_id: int, data: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    app = _recruiter_app(db, user, application_id)
    iv = db.scalar(select(Interview).where(Interview.application_id == app.id))
    if not iv or iv.status != "completed":
        raise HTTPException(409, "Interview is not completed yet")
    db.add(InterviewFeedback(interview_id=iv.id, reviewer_id=user.id, rating=data.rating, comments=data.comments))
    db.commit()
    return {"ok": True}


# ---------------- scheduling ----------------
class ScheduleIn(BaseModel):
    scheduled_at: datetime
    duration_minutes: int = Field(30, ge=10, le=240)
    mode: str = Field("ai", pattern="^(ai|video|onsite)$")
    location: str | None = Field(None, max_length=300)  # meeting link or address
    note: str | None = Field(None, max_length=1000)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def slot_dict(sl: InterviewSlot, include_candidate: bool = False) -> dict:
    app = sl.application
    d = {"id": sl.id, "application_id": sl.application_id, "scheduled_at": sl.scheduled_at, "duration_minutes": sl.duration_minutes,
         "mode": sl.mode, "location": sl.location, "note": sl.note, "status": sl.status,
         "job_title": app.job.title, "company": app.job.company.name}
    if include_candidate:
        d["candidate"] = app.user.full_name
    return d


@router.post("/application/{application_id}/schedule", status_code=201)
def schedule(application_id: int, data: ScheduleIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    app = _recruiter_app(db, user, application_id)
    when = _utc(data.scheduled_at)
    if when <= datetime.now(timezone.utc):
        raise HTTPException(422, "Interview time must be in the future")
    if app.stage in (Stage.rejected, Stage.selected):
        raise HTTPException(409, "This application is closed")
    sl = InterviewSlot(application_id=app.id, scheduled_by=user.id, scheduled_at=when, duration_minutes=data.duration_minutes,
                       mode=data.mode, location=data.location, note=data.note)
    db.add(sl)
    db.flush()
    notify(db, app.user_id, "interview", "Interview scheduled",
           f"{app.job.title} at {app.job.company.name}: {when:%a %d %b %Y, %H:%M} UTC ({data.mode}). {data.location or ''} {data.note or ''}".strip(),
           email=True)
    db.commit()
    db.refresh(sl)
    return slot_dict(sl, True)


@router.get("/schedule/recruiter")
def recruiter_schedule(db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
    from ..models import Job

    q = select(InterviewSlot).join(Application, Application.id == InterviewSlot.application_id).join(Job, Job.id == Application.job_id)
    if user.role != Role.admin:
        q = q.where(Job.company_id.in_(ids or {0}))
    return [slot_dict(x, True) for x in db.scalars(q.order_by(InterviewSlot.scheduled_at))]


@router.get("/schedule/me")
def my_schedule(db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    q = select(InterviewSlot).join(Application, Application.id == InterviewSlot.application_id).where(
        Application.user_id == user.id, InterviewSlot.status == "scheduled").order_by(InterviewSlot.scheduled_at)
    return [slot_dict(x) for x in db.scalars(q)]


@router.delete("/schedule/{slot_id}")
def cancel_slot(slot_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    sl = db.get(InterviewSlot, slot_id)
    if not sl:
        raise HTTPException(404, "Slot not found")
    _recruiter_app(db, user, sl.application_id)
    sl.status = "cancelled"
    notify(db, sl.application.user_id, "interview", "Interview cancelled",
           f"Your interview for {sl.application.job.title} on {_utc(sl.scheduled_at):%d %b %Y, %H:%M} UTC was cancelled.", email=True)
    db.commit()
    return {"ok": True}
