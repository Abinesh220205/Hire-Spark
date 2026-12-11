"""Recruiter round board: tick candidates -> advance them (optionally scheduled); unticked ones are politely declined.
Also the recruiter-authored AI-interview question set (2 minutes per question)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_recruiter
from ..models import (Application, ApplicationStatusHistory, Interview, InterviewFeedback, InterviewQuestion, InterviewSlot, Job, Stage, User)
from ..services import rounds as R
from ..services.notifier import notify
from ..services.windows import fmt_ist
from .assessments import ensure_assessment
from .recruiter import _job_for, _rows, _utc

router = APIRouter(prefix="/recruiter", tags=["recruiter"])
MAX_AI_Q = 15
AI_SECONDS = 120


# ------------------------------------------------------------------ round board
@router.get("/jobs/{job_id}/rounds")
def round_board(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """Candidates grouped by round with their scores, plus how many manual questions each round has."""
    job = _job_for(db, user, job_id)
    rows = _rows(db, job)
    rounds = []
    for key in R.ROUND_ORDER:
        stages = {s.value for s in R.STAGES_OF[key]}
        cands = [r for r in rows if r["stage"] in stages]
        rounds.append({"key": key, "label": R.ROUND_LABEL.get(key, "Resume screening"), "next_label": "Selected" if key == "ai_interview" else R.ROUND_LABEL[R.TARGET_OF[key]],
                       "candidates": sorted(cands, key=lambda r: (-(r["percentage"] or 0), -(r["interview_score"] or 0), -(r["ats_score"] or 0)))})
    return {"job": {"id": job.id, "title": job.title}, "questions": R.question_counts(db, job.id), "rounds": rounds}


class AdvanceIn(BaseModel):
    from_round: str = Field(pattern="^(resume|aptitude|technical|ai_interview)$")
    advance_ids: list[int] = Field(default_factory=list, max_length=500)   # ticked
    decline_ids: list[int] = Field(default_factory=list, max_length=500)   # visible but not ticked
    schedule_at: datetime | None = None   # deadline for the next test, or the AI-interview slot
    decline_note: str | None = Field(None, max_length=500)


@router.post("/jobs/{job_id}/advance")
def advance(job_id: int, data: AdvanceIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = _job_for(db, user, job_id)
    if not data.advance_ids and not data.decline_ids:
        raise HTTPException(422, "Nothing selected")
    if set(data.advance_ids) & set(data.decline_ids):
        raise HTTPException(422, "A candidate cannot be both advanced and declined")
    target = R.TARGET_OF[data.from_round]
    if data.advance_ids:
        why = R.missing_questions(db, job.id, target)
        if why:
            raise HTTPException(409, why)
    when = None
    if data.schedule_at:
        when = _utc(data.schedule_at)
        if when <= datetime.now(timezone.utc):
            raise HTTPException(422, "Choose a time in the future")
    stages = R.STAGES_OF[data.from_round]
    advanced, declined, skipped = [], [], []

    def load(aid: int):
        a = db.get(Application, aid)
        if not a or a.job_id != job.id:
            skipped.append({"application_id": aid, "reason": "Application not found for this job"})
            return None
        if a.stage not in stages:
            skipped.append({"application_id": aid, "candidate": a.user.full_name, "reason": "No longer in this round"})
            return None
        return a

    for aid in dict.fromkeys(data.advance_ids):
        a = load(aid)
        if not a:
            continue
        if target == Stage.selected:
            iv = db.scalar(select(Interview).where(Interview.application_id == a.id))
            if not (iv and iv.status == "completed"):
                skipped.append({"application_id": aid, "candidate": a.user.full_name, "reason": "AI interview not completed yet"})
                continue
            if not db.scalar(select(InterviewFeedback.id).where(InterviewFeedback.interview_id == iv.id)):
                skipped.append({"application_id": aid, "candidate": a.user.full_name, "reason": "Submit your interview review first"})
                continue
        a.stage = target
        db.add(ApplicationStatusHistory(application_id=a.id, stage=target, note=f"Advanced by recruiter from {data.from_round.replace('_', ' ')}", changed_by=user.id))
        if target == Stage.selected:
            R.congratulate(db, a, user)
        else:
            label = R.ROUND_LABEL[target]
            if target in (Stage.aptitude, Stage.technical):
                asm = ensure_assessment(db, a)
                if when and asm:
                    asm.due_at = when
            elif when:
                db.add(InterviewSlot(application_id=a.id, scheduled_by=user.id, scheduled_at=when, duration_minutes=30, mode="ai"))
            extra = f" Please complete it by {fmt_ist(when)}." if when else ""
            notify(db, a.user_id, "status", f"You are through to the {label.lower()}!",
                   f"Congratulations - you have been shortlisted for the {label.lower()} for {job.title} at {job.company.name}.{extra}",
                   email=True, link="/assessments" if target != Stage.ai_interview else "/applications")
        advanced.append({"application_id": aid, "candidate": a.user.full_name})
    for aid in dict.fromkeys(data.decline_ids):
        a = load(aid)
        if not a:
            continue
        R.polite_decline(db, a, user, data.decline_note)
        declined.append({"application_id": aid, "candidate": a.user.full_name})
    db.commit()
    return {"advanced": advanced, "declined": declined, "skipped": skipped, "to": target.value}


# ------------------------------------------------------------------ recruiter-authored AI interview questions
class IQIn(BaseModel):
    prompt: str = Field(min_length=10, max_length=1000)


def _iq(q: InterviewQuestion) -> dict:
    return {"id": q.id, "job_id": q.job_id, "prompt": q.prompt, "position": q.position, "seconds": q.seconds}


@router.get("/jobs/{job_id}/interview-questions")
def list_interview_questions(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = _job_for(db, user, job_id)
    qs = db.scalars(select(InterviewQuestion).where(InterviewQuestion.job_id == job.id).order_by(InterviewQuestion.position, InterviewQuestion.id))
    return {"seconds_per_question": AI_SECONDS, "max": MAX_AI_Q, "questions": [_iq(q) for q in qs]}


@router.post("/jobs/{job_id}/interview-questions", status_code=201)
def add_interview_question(job_id: int, data: IQIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = _job_for(db, user, job_id)
    n = len(list(db.scalars(select(InterviewQuestion.id).where(InterviewQuestion.job_id == job.id))))
    if n >= MAX_AI_Q:
        raise HTTPException(409, f"At most {MAX_AI_Q} interview questions per job")
    q = InterviewQuestion(job_id=job.id, prompt=data.prompt.strip(), position=n, seconds=AI_SECONDS, created_by=user.id)
    db.add(q)
    db.commit()
    return _iq(q)


def _own_iq(db: Session, user: User, qid: int) -> InterviewQuestion:
    q = db.get(InterviewQuestion, qid)
    if not q:
        raise HTTPException(404, "Question not found")
    _job_for(db, user, q.job_id)
    return q


@router.put("/interview-questions/{qid}")
def edit_interview_question(qid: int, data: IQIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    q = _own_iq(db, user, qid)
    q.prompt = data.prompt.strip()
    db.commit()
    return _iq(q)


@router.delete("/interview-questions/{qid}", status_code=204)
def delete_interview_question(qid: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    q = _own_iq(db, user, qid)
    db.delete(q)
    db.commit()
