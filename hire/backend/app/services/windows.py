"""Application-window helpers shared by the jobs and applications routers."""
from datetime import datetime, timedelta, timezone


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def apply_status(start: datetime | None, deadline: datetime | None, now: datetime | None = None) -> str:
    """open | upcoming | expired."""
    now = now or datetime.now(timezone.utc)
    start, deadline = _aware(start), _aware(deadline)
    if deadline and now > deadline:
        return "expired"
    if start and now < start:
        return "upcoming"
    return "open"


IST = timezone(timedelta(hours=5, minutes=30))


def fmt_ist(dt: datetime) -> str:
    return _aware(dt).astimezone(IST).strftime("%a %d %b %Y, %I:%M %p IST")


def round_window_error(db, job_id: int, kind: str, now: datetime | None = None) -> str | None:
    """If the recruiter fixed a common window for this round, return why the candidate cannot start now (else None)."""
    from sqlalchemy import select

    from ..models import RoundSchedule

    rs = db.scalar(select(RoundSchedule).where(RoundSchedule.job_id == job_id, RoundSchedule.kind == kind))
    if not rs:
        return None
    now = now or datetime.now(timezone.utc)
    if now < _aware(rs.opens_at):
        return f"This round opens for everyone on {fmt_ist(rs.opens_at)}."
    if rs.closes_at and now > _aware(rs.closes_at):
        return f"The window for this round closed on {fmt_ist(rs.closes_at)}. Contact the recruiter for a new slot."
    return None
