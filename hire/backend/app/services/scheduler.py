"""Background reminders: interviews (24h and 1h before) and assessment deadlines (24h before due)."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import Application, Assessment, AssessmentAttempt, InterviewSlot
from .notifier import notify

log = logging.getLogger("hirespark.scheduler")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def run_reminders(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    sent = {"interview_24h": 0, "interview_1h": 0, "assessment": 0}
    for sl in db.scalars(select(InterviewSlot).where(InterviewSlot.status == "scheduled")):
        when = _aware(sl.scheduled_at)
        left = when - now
        app = sl.application
        label = f"{app.job.title} at {app.job.company.name} on {when:%a %d %b, %H:%M} UTC"
        if timedelta(0) < left <= timedelta(hours=1) and not sl.reminded_1h:
            sl.reminded_1h = sl.reminded_24h = True
            notify(db, app.user_id, "reminder", "Interview in 1 hour", f"Reminder: {label}.", email=True)
            sent["interview_1h"] += 1
        elif timedelta(hours=1) < left <= timedelta(hours=24) and not sl.reminded_24h:
            sl.reminded_24h = True
            notify(db, app.user_id, "reminder", "Interview tomorrow", f"Reminder: {label}.", email=True)
            sent["interview_24h"] += 1
        elif left <= timedelta(0) and sl.status == "scheduled" and left < -timedelta(hours=6):
            sl.status = "done"
    for a in db.scalars(select(Assessment).where(Assessment.reminded.is_(False), Assessment.due_at.is_not(None))):
        left = _aware(a.due_at) - now
        if timedelta(0) < left <= timedelta(hours=24):
            done = db.scalar(select(AssessmentAttempt.id).where(AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.submitted_at.is_not(None)))
            app = db.get(Application, a.application_id)
            if not done and app:
                notify(db, app.user_id, "reminder", f"{a.kind.title()} assessment due soon",
                       f"Your {a.kind} assessment for {app.job.title} is due {_aware(a.due_at):%d %b %Y, %H:%M} UTC.", email=True)
                sent["assessment"] += 1
            a.reminded = True
    db.commit()
    return sent


async def reminder_loop(interval_seconds: int = 60) -> None:
    while True:
        try:
            with SessionLocal() as db:
                run_reminders(db)
        except Exception:
            log.exception("reminder run failed")
        await asyncio.sleep(interval_seconds)
