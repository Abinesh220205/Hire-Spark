"""Recruiter-driven round pipeline: advance ticked candidates, politely decline the rest, congratulate the selected."""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Application, ApplicationStatusHistory, InterviewQuestion, Message, Question, Stage, User
from .notifier import _push, notify

# the rounds a recruiter works through, in order. "resume" covers both pre-assessment stages.
ROUND_ORDER = ["resume", "aptitude", "technical", "ai_interview"]
STAGES_OF = {"resume": (Stage.submitted, Stage.resume_screening), "aptitude": (Stage.aptitude,),
             "technical": (Stage.technical,), "ai_interview": (Stage.ai_interview,)}
TARGET_OF = {"resume": Stage.aptitude, "aptitude": Stage.technical, "technical": Stage.ai_interview, "ai_interview": Stage.selected}
ROUND_LABEL = {"resume": "Resume screening", "aptitude": "Aptitude test", "technical": "Technical test", "ai_interview": "AI interview",
               Stage.aptitude: "Aptitude test", Stage.technical: "Technical test", Stage.ai_interview: "AI interview"}
TECH_FORBIDDEN = ("mcq", "blank")


def question_counts(db: Session, job_id: int) -> dict:
    def n(kind: str) -> int:
        return db.scalar(select(func.count(Question.id)).where(Question.job_id == job_id, Question.kind == kind)) or 0

    return {"aptitude": n("aptitude"), "technical": n("technical"),
            "ai_interview": db.scalar(select(func.count(InterviewQuestion.id)).where(InterviewQuestion.job_id == job_id)) or 0}


def missing_questions(db: Session, job_id: int, target: Stage) -> str | None:
    """A round cannot open until the recruiter has written its questions (nothing is generated at random)."""
    kind = {Stage.aptitude: "aptitude", Stage.technical: "technical", Stage.ai_interview: "ai_interview"}.get(target)
    if kind and question_counts(db, job_id)[kind] == 0:
        return f"Add your own {ROUND_LABEL[target].lower()} questions for this job first - none are generated automatically."
    return None


def send_chat(db: Session, sender: User, recipient_id: int, body: str) -> Message:
    m = Message(sender_id=sender.id, recipient_id=recipient_id, body=body)
    db.add(m)
    db.flush()
    _push(recipient_id, {"type": "message", "id": m.id, "sender_id": sender.id, "recipient_id": recipient_id, "body": body,
                         "is_read": False, "created_at": str(datetime.now(timezone.utc)), "sender_name": sender.full_name})
    return m


def congratulate(db: Session, app: Application, sender: User) -> None:
    first = app.user.full_name.split()[0]
    body = (f"Congratulations {first}! You have been selected for {app.job.title} at {app.job.company.name}. "
            "Our team is delighted to welcome you. We will share the offer details and joining steps here shortly. "
            "Please reply to this message if you have any questions.")
    send_chat(db, sender, app.user_id, body)
    notify(db, app.user_id, "status", "You are selected!", f"Congratulations! {app.job.company.name} selected you for {app.job.title}.",
           email=True, link=f"/messages?user={sender.id}")


def polite_decline(db: Session, app: Application, sender: User, extra: str | None = None) -> None:
    first = app.user.full_name.split()[0]
    note = (f"Thank you for your time and effort, {first}. After careful consideration we will not be moving forward with your "
            f"application for {app.job.title} at {app.job.company.name} at this stage. This is not a reflection of your potential - "
            "we will keep your profile and warmly encourage you to apply for future openings. We wish you every success.")
    if extra and extra.strip():
        note += f"\n\nFrom the recruiter: {extra.strip()}"
    app.stage = Stage.rejected
    app.recruiter_feedback = note
    db.add(ApplicationStatusHistory(application_id=app.id, stage=Stage.rejected, note="Declined after round review", changed_by=sender.id))
    notify(db, app.user_id, "status", f"Update on your {app.job.title} application", note, email=True, link="/applications")
