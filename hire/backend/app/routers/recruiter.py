"""Recruiter tools: report dashboards, CSV export, common round windows, bulk interview scheduling and the final-round message."""
import csv
import io
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_recruiter
from ..models import (Application, ApplicationStatusHistory, Assessment, AssessmentAttempt, CompanyMember, Interview,
                      InterviewFeedback, InterviewSlot, Job, Message, Recording, Role, RoundSchedule, Stage, User)
from ..services.notifier import _push, notify
from ..services.windows import fmt_ist

router = APIRouter(prefix="/recruiter", tags=["recruiter"])

ROUND_KINDS = ("aptitude", "technical", "ai_interview")
STAGE_FOR_KIND = {"aptitude": Stage.aptitude, "technical": Stage.technical, "ai_interview": Stage.ai_interview}
CLOSED = (Stage.rejected, Stage.selected)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _job_for(db: Session, user: User, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if user.role != Role.admin:
        ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
        if job.company_id not in ids:
            raise HTTPException(404, "Job not found")
    return job


# ---------------------------------------------------------------- reports
def _rows(db: Session, job: Job) -> list[dict]:
    apps = db.scalars(select(Application).where(Application.job_id == job.id)).all()
    ids = [a.id for a in apps]
    attempts: dict[tuple[int, str], AssessmentAttempt] = {}
    assess: dict[int, Assessment] = {}
    if ids:
        for a in db.scalars(select(Assessment).where(Assessment.application_id.in_(ids))):
            assess[a.id] = a
        for att in db.scalars(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id.in_(assess.keys() or {0}))):
            a = assess[att.assessment_id]
            attempts[(a.application_id, a.kind)] = att
    ivs = {iv.application_id: iv for iv in db.scalars(select(Interview).where(Interview.application_id.in_(ids or {0})))}
    fb = {}
    if ivs:
        for iid, avg in db.execute(select(InterviewFeedback.interview_id, func.avg(InterviewFeedback.rating))
                                   .where(InterviewFeedback.interview_id.in_([i.id for i in ivs.values()])).group_by(InterviewFeedback.interview_id)):
            fb[iid] = round(float(avg), 1)
    rec = set()
    if attempts or ivs:
        for kind, rid in db.execute(select(Recording.kind, Recording.ref_id).distinct()):
            rec.add((kind, rid))
    out = []
    for a in apps:
        row = {"application_id": a.id, "candidate": a.user.full_name, "email": a.user.email, "stage": a.stage.value, "ats_score": a.ats_score}
        got = poss = 0.0
        viol_total = 0
        recorded = False
        for kind in ("aptitude", "technical"):
            att = attempts.get((a.id, kind))
            done = bool(att and att.submitted_at)
            asm = next((x for x in assess.values() if x.application_id == a.id and x.kind == kind), None)
            row[f"{kind}_score"] = att.score if done else None
            row[f"{kind}_total"] = asm.total_marks if asm else None
            row[f"{kind}_done"] = done
            row[f"{kind}_passed"] = att.passed if done else None
            if done and asm:
                got += att.score or 0
                poss += asm.total_marks
            if att:
                viol_total += len(att.violations or [])
                recorded = recorded or ("assessment", att.id) in rec
                row[f"{kind}_attempt_id"] = att.id
                row[f"{kind}_terminated"] = att.terminated
        iv = ivs.get(a.id)
        row["interview_done"] = bool(iv and iv.status == "completed")
        row["interview_score"] = (iv.report or {}).get("overall") if iv and iv.report else None
        row["interview_rating"] = fb.get(iv.id) if iv else None
        row["interview_id"] = iv.id if iv else None
        if iv:
            viol_total += len(iv.violations or [])
            recorded = recorded or ("interview", iv.id) in rec
        row["violations"] = viol_total
        row["has_recording"] = recorded
        row["marks"] = round(got, 1)
        row["marks_possible"] = round(poss, 1)
        row["percentage"] = round(100 * got / poss, 1) if poss else None
        row["completed_all_rounds"] = bool(row["aptitude_done"] and row["technical_done"] and row["interview_done"])
        out.append(row)
    return out


def _rank(rows: list[dict]) -> list[dict]:
    ranked = sorted((r for r in rows if r["percentage"] is not None or r["interview_score"] is not None),
                    key=lambda r: (-(r["percentage"] or 0), -(r["interview_score"] or 0), -(r["ats_score"] or 0)))
    return [{**r, "rank": i + 1} for i, r in enumerate(ranked)]


@router.get("/jobs/{job_id}/reports")
def job_reports(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = _job_for(db, user, job_id)
    rows = _rows(db, job)
    funnel = {s.value: 0 for s in Stage}
    for r in rows:
        funnel[r["stage"]] += 1
    pct = [r["percentage"] for r in rows if r["percentage"] is not None]
    return {
        "job": {"id": job.id, "title": job.title, "vacancies": job.vacancies},
        "summary": {"applicants": len(rows), "took_aptitude": sum(r["aptitude_done"] for r in rows),
                    "took_technical": sum(r["technical_done"] for r in rows), "completed_interview": sum(r["interview_done"] for r in rows),
                    "completed_all_rounds": sum(r["completed_all_rounds"] for r in rows), "flagged": sum(1 for r in rows if r["violations"] >= 3),
                    "average_percentage": round(sum(pct) / len(pct), 1) if pct else None},
        "funnel": funnel,
        "leaderboard": _rank(rows),
        "completed_all_rounds": [r for r in _rank(rows) if r["completed_all_rounds"]],
        "interview_attendees": [r for r in rows if r["interview_done"]],
        "not_attended": [r for r in rows if not r["completed_all_rounds"] and r["stage"] not in ("rejected",)],
        "proctoring": sorted((r for r in rows if r["violations"] or r["has_recording"]), key=lambda r: -r["violations"]),
    }


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    q = select(Job)
    if user.role != Role.admin:
        ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
        q = q.where(Job.company_id.in_(ids or {0}))
    out = []
    for job in db.scalars(q.order_by(Job.id)):
        counts = dict(db.execute(select(Application.stage, func.count(Application.id)).where(Application.job_id == job.id).group_by(Application.stage)).all())
        total = sum(counts.values())
        out.append({"job_id": job.id, "title": job.title, "vacancies": job.vacancies, "applicants": total,
                    "in_assessment": sum(v for k, v in counts.items() if k in (Stage.aptitude, Stage.technical, Stage.ai_interview)),
                    "selected": counts.get(Stage.selected, 0), "rejected": counts.get(Stage.rejected, 0)})
    return {"jobs": out, "totals": {k: sum(j[k] for j in out) for k in ("applicants", "in_assessment", "selected", "rejected")}}


def _safe(v):
    """Neutralise spreadsheet formula injection in exported CSV cells."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return "" if v is None else v


CSV_COLUMNS = {
    "leaderboard": ["rank", "candidate", "email", "marks", "marks_possible", "percentage", "interview_score", "interview_rating", "ats_score", "stage"],
    "attended": ["candidate", "email", "aptitude_score", "technical_score", "interview_score", "interview_rating", "marks", "percentage", "stage"],
    "proctoring": ["candidate", "email", "violations", "aptitude_terminated", "technical_terminated", "has_recording", "stage"],
    "all": ["candidate", "email", "stage", "ats_score", "aptitude_score", "technical_score", "interview_score", "interview_rating", "marks", "marks_possible", "percentage", "violations", "completed_all_rounds"],
}


@router.get("/jobs/{job_id}/export.csv")
def export_csv(job_id: int, report: str = "all", db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    if report not in CSV_COLUMNS:
        raise HTTPException(422, "Unknown report")
    job = _job_for(db, user, job_id)
    rows = _rows(db, job)
    if report == "leaderboard":
        rows = _rank(rows)
    elif report == "attended":
        rows = [r for r in _rank(rows) if r["completed_all_rounds"]]
    elif report == "proctoring":
        rows = [r for r in rows if r["violations"] or r["has_recording"]]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS[report])
    for r in rows:
        w.writerow([_safe(r.get(c)) for c in CSV_COLUMNS[report]])
    name = re.sub(r"[^a-z0-9]+", "-", job.title.lower()).strip("-")
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}-{report}.csv"'})


# ---------------------------------------------------------------- common windows (everyone sits the round together)
class RoundWindowIn(BaseModel):
    kind: str = Field(pattern="^(aptitude|technical|ai_interview)$")
    opens_at: datetime
    closes_at: datetime | None = None
    announce: bool = True


def _window_dict(rs: RoundSchedule) -> dict:
    return {"kind": rs.kind, "opens_at": rs.opens_at, "closes_at": rs.closes_at}


@router.get("/jobs/{job_id}/round-windows")
def list_windows(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    _job_for(db, user, job_id)
    return [_window_dict(r) for r in db.scalars(select(RoundSchedule).where(RoundSchedule.job_id == job_id))]


@router.put("/jobs/{job_id}/round-windows")
def set_window(job_id: int, data: RoundWindowIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = _job_for(db, user, job_id)
    opens, closes = _utc(data.opens_at), _utc(data.closes_at) if data.closes_at else None
    if closes and closes <= opens:
        raise HTTPException(422, "The window must close after it opens")
    if (closes or opens) <= datetime.now(timezone.utc):
        raise HTTPException(422, "Choose a time in the future")
    rs = db.scalar(select(RoundSchedule).where(RoundSchedule.job_id == job.id, RoundSchedule.kind == data.kind))
    if rs:
        rs.opens_at, rs.closes_at, rs.created_by = opens, closes, user.id
    else:
        rs = RoundSchedule(job_id=job.id, kind=data.kind, opens_at=opens, closes_at=closes, created_by=user.id)
        db.add(rs)
    stage = STAGE_FOR_KIND[data.kind]
    apps = db.scalars(select(Application).where(Application.job_id == job.id, Application.stage == stage)).all()
    if closes and data.kind != "ai_interview":  # existing, not-yet-started assessments inherit the deadline
        for a in db.scalars(select(Assessment).where(Assessment.application_id.in_([x.id for x in apps] or [0]), Assessment.kind == data.kind)):
            a.due_at = closes
    label = {"aptitude": "aptitude test", "technical": "technical test", "ai_interview": "AI interview"}[data.kind]
    n = 0
    if data.announce:
        text = f"Your {label} for {job.title} at {job.company.name} opens on {fmt_ist(opens)}" + (f" and closes on {fmt_ist(closes)}." if closes else ".")
        for a in apps:
            notify(db, a.user_id, "interview", f"{label.capitalize()} scheduled", text, email=True, link="/assessments")
            n += 1
    db.commit()
    return {**_window_dict(rs), "notified": n, "candidates_at_stage": len(apps)}


@router.delete("/jobs/{job_id}/round-windows/{kind}", status_code=204)
def clear_window(job_id: int, kind: str, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    _job_for(db, user, job_id)
    rs = db.scalar(select(RoundSchedule).where(RoundSchedule.job_id == job_id, RoundSchedule.kind == kind))
    if rs:
        db.delete(rs)
        db.commit()


# ---------------------------------------------------------------- bulk interview slots
class BulkInterviewIn(BaseModel):
    scheduled_at: datetime
    duration_minutes: int = Field(30, ge=10, le=240)
    mode: str = Field("ai", pattern="^(ai|video|onsite)$")
    location: str | None = Field(None, max_length=500)
    note: str | None = Field(None, max_length=1000)
    application_ids: list[int] | None = None  # None = every open applicant of the job
    stages: list[Stage] | None = None          # optional filter when application_ids is omitted


@router.post("/jobs/{job_id}/bulk-interview", status_code=201)
def bulk_interview(job_id: int, data: BulkInterviewIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    job = _job_for(db, user, job_id)
    when = _utc(data.scheduled_at)
    if when <= datetime.now(timezone.utc):
        raise HTTPException(422, "Interview time must be in the future")
    if data.mode == "video" and not (data.location and data.location.lower().startswith("https://")):
        raise HTTPException(422, "A video interview needs an https:// meeting link")
    if data.mode == "onsite" and not data.location:
        raise HTTPException(422, "An onsite interview needs an address")
    q = select(Application).where(Application.job_id == job.id, Application.stage.notin_(CLOSED))
    if data.application_ids is not None:
        q = q.where(Application.id.in_(data.application_ids or [0]))
    if data.stages:
        q = q.where(Application.stage.in_(data.stages))
    apps = db.scalars(q).all()
    created = skipped = 0
    text = f"{job.title} at {job.company.name}: {fmt_ist(when)} ({data.mode}). {data.location or ''} {data.note or ''}".strip()
    for a in apps:
        dup = db.scalar(select(InterviewSlot.id).where(InterviewSlot.application_id == a.id, InterviewSlot.scheduled_at == when, InterviewSlot.status == "scheduled"))
        if dup:
            skipped += 1
            continue
        db.add(InterviewSlot(application_id=a.id, scheduled_by=user.id, scheduled_at=when, duration_minutes=data.duration_minutes,
                             mode=data.mode, location=data.location, note=data.note))
        notify(db, a.user_id, "interview", "Interview scheduled", text, email=True, link="/applications")
        created += 1
    db.commit()
    return {"created": created, "skipped_duplicates": skipped, "candidates": len(apps)}


# ---------------------------------------------------------------- final round message
class NextStepIn(BaseModel):
    application_ids: list[int] = Field(min_length=1, max_length=500)
    mode: str = Field(pattern="^(onsite|video)$")
    scheduled_at: datetime
    duration_minutes: int = Field(45, ge=10, le=480)
    platform: str = Field("zoom", pattern="^(zoom|meet|teams|other)$")
    meeting_link: str | None = Field(None, max_length=500)
    address: str | None = Field(None, max_length=500)
    note: str | None = Field(None, max_length=1000)

    @field_validator("meeting_link")
    @classmethod
    def _https(cls, v: str | None):
        if v and not re.fullmatch(r"https://[^\s<>\"']+", v.strip()):
            raise ValueError("Meeting link must start with https:// and contain no spaces")
        return v.strip() if v else v


PLATFORM = {"zoom": "Zoom", "meet": "Google Meet", "teams": "Microsoft Teams", "other": "Video call"}


@router.post("/next-step")
def next_step(data: NextStepIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """After all rounds: tell candidates the next step is an onsite meeting or a video call (date, time, link/address)."""
    when = _utc(data.scheduled_at)
    if when <= datetime.now(timezone.utc):
        raise HTTPException(422, "Choose a time in the future")
    if data.mode == "video" and not data.meeting_link:
        raise HTTPException(422, "Add the meeting link for a video call")
    if data.mode == "onsite" and not (data.address and data.address.strip()):
        raise HTTPException(422, "Add the address for an onsite meeting")
    ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
    sent, skipped = [], []
    for aid in dict.fromkeys(data.application_ids):
        a = db.get(Application, aid)
        if not a or (user.role != Role.admin and a.job.company_id not in ids):
            skipped.append({"application_id": aid, "reason": "Application not found"})
            continue
        iv = db.scalar(select(Interview).where(Interview.application_id == a.id))
        reviewed = iv and db.scalar(select(InterviewFeedback.id).where(InterviewFeedback.interview_id == iv.id))
        if a.stage in CLOSED:
            skipped.append({"application_id": aid, "candidate": a.user.full_name, "reason": "Application is closed"})
        elif not (iv and iv.status == "completed"):
            skipped.append({"application_id": aid, "candidate": a.user.full_name, "reason": "AI interview not completed yet"})
        elif not reviewed:
            skipped.append({"application_id": aid, "candidate": a.user.full_name, "reason": "Submit your interview review first"})
        else:
            place = f"Video call on {PLATFORM[data.platform]}\nJoin link: {data.meeting_link}" if data.mode == "video" else f"Onsite meeting\nAddress: {data.address}"
            body = (f"Hi {a.user.full_name.split()[0]}, congratulations on completing all the rounds for {a.job.title} at {a.job.company.name}!\n"
                    f"The next step is a {'video call' if data.mode == 'video' else 'onsite meeting'}.\n\n"
                    f"Date & time: {fmt_ist(when)}\nDuration: {data.duration_minutes} minutes\n{place}"
                    + (f"\n\nNote: {data.note}" if data.note else "") + "\n\nPlease reply here to confirm.")
            db.add(InterviewSlot(application_id=a.id, scheduled_by=user.id, scheduled_at=when, duration_minutes=data.duration_minutes, mode=data.mode,
                                 location=data.meeting_link if data.mode == "video" else data.address, note=data.note))
            m = Message(sender_id=user.id, recipient_id=a.user_id, body=body)
            db.add(m)
            db.add(ApplicationStatusHistory(application_id=a.id, stage=a.stage, note=f"Final round: {data.mode} on {fmt_ist(when)}", changed_by=user.id))
            db.flush()
            notify(db, a.user_id, "interview", f"Next step: {data.mode} meeting", body, email=True, link=f"/messages?user={user.id}")
            _push(a.user_id, {"type": "message", "id": m.id, "sender_id": user.id, "recipient_id": a.user_id, "body": body,
                              "is_read": False, "created_at": str(datetime.now(timezone.utc)), "sender_name": user.full_name})
            sent.append({"application_id": aid, "candidate": a.user.full_name})
    db.commit()
    return {"sent": len(sent), "skipped": skipped, "recipients": sent}


# ---------------------------------------------------------------- v3: per-test leaderboards, filters, PDF/Excel, top performers, talent search
TESTS = ("aptitude", "technical", "interview")


def _filter(rows: list[dict], q: str | None, stage: str | None, min_pct: float | None, max_pct: float | None, test: str | None,
            passed: bool | None, flagged: bool | None) -> list[dict]:
    out = []
    for r in rows:
        if q and q.lower() not in f"{r['candidate']} {r['email']}".lower():
            continue
        if stage and r["stage"] != stage:
            continue
        val = r["percentage"] if test is None else (
            (100 * r["aptitude_score"] / r["aptitude_total"] if r["aptitude_done"] and r["aptitude_total"] else None) if test == "aptitude" else
            (100 * r["technical_score"] / r["technical_total"] if r["technical_done"] and r["technical_total"] else None) if test == "technical" else
            r["interview_score"])
        if (min_pct is not None or max_pct is not None) and val is None:
            continue
        if min_pct is not None and val < min_pct:
            continue
        if max_pct is not None and val > max_pct:
            continue
        if test and val is None:
            continue
        if passed is not None and test in ("aptitude", "technical") and r.get(f"{test}_passed") is not passed:
            continue
        if flagged is not None and (r["violations"] >= 3) is not flagged:
            continue
        out.append(r)
    return out


def _test_board(rows: list[dict], test: str) -> list[dict]:
    board = []
    for r in rows:
        if test in ("aptitude", "technical"):
            if not r[f"{test}_done"] or not r[f"{test}_total"]:
                continue
            score, total = r[f"{test}_score"] or 0, r[f"{test}_total"]
            board.append({"application_id": r["application_id"], "candidate": r["candidate"], "email": r["email"], "score": score, "total": total,
                          "percentage": round(100 * score / total, 1), "passed": r[f"{test}_passed"], "violations": r["violations"]})
        elif r["interview_score"] is not None:
            board.append({"application_id": r["application_id"], "candidate": r["candidate"], "email": r["email"], "score": r["interview_score"], "total": 100,
                          "percentage": float(r["interview_score"]), "passed": None, "violations": r["violations"]})
    board.sort(key=lambda x: (-x["percentage"], x["violations"]))
    return [{**b, "rank": i + 1} for i, b in enumerate(board)]


@router.get("/jobs/{job_id}/leaderboards")
def leaderboards(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """Overall top marks plus a separate ranking for each test."""
    rows = _rows(db, _job_for(db, user, job_id))
    return {"overall": _rank(rows)[:25], **{t: _test_board(rows, t)[:25] for t in TESTS}}


@router.get("/jobs/{job_id}/candidates")
def candidates(job_id: int, q: str | None = None, stage: str | None = None, min_percentage: float | None = None, max_percentage: float | None = None,
               test: str | None = None, passed: bool | None = None, flagged: bool | None = None, sort: str = "marks",
               db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    if test and test not in TESTS:
        raise HTTPException(422, "Unknown test")
    rows = _filter(_rows(db, _job_for(db, user, job_id)), q, stage, min_percentage, max_percentage, test, passed, flagged)
    keys = {"marks": lambda r: -(r["percentage"] or -1), "name": lambda r: r["candidate"].lower(), "ats": lambda r: -(r["ats_score"] or 0), "violations": lambda r: -r["violations"]}
    if sort not in keys:
        raise HTTPException(422, "Unknown sort")
    return {"count": len(rows), "candidates": sorted(rows, key=keys[sort])}


@router.get("/top-performers")
def top_performers(limit: int = 10, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """Best candidates across all of the recruiter's jobs, overall and per test."""
    q = select(Job)
    ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
    q = q.where(Job.company_id.in_(ids or {0}))
    allrows = []
    for job in db.scalars(q):
        for r in _rows(db, job):
            allrows.append({**r, "job_id": job.id, "job": job.title})
    limit = max(1, min(limit, 50))
    out = {"overall": [{**r, "rank": i + 1} for i, r in enumerate(_rank(allrows)[:limit])]}
    for t in TESTS:
        b = _test_board(allrows, t)[:limit]
        by_app = {r["application_id"]: r for r in allrows}
        out[t] = [{**x, "job": by_app[x["application_id"]]["job"]} for x in b]
    return out


def _report_table(db: Session, job: Job, report: str, q, stage, min_pct, test):
    rows = _filter(_rows(db, job), q, stage, min_pct, None, test, None, None)
    if report == "leaderboard":
        rows = _rank(rows)
        cols = ["rank", "candidate", "email", "marks", "marks_possible", "percentage", "interview_score", "ats_score", "stage"]
    elif report in TESTS:
        b = _test_board(rows, report)
        return ["rank", "candidate", "email", "score", "total", "percentage", "passed", "violations"], b
    elif report == "attended":
        rows = [r for r in _rank(rows) if r["completed_all_rounds"]]
        cols = CSV_COLUMNS["attended"]
    elif report == "proctoring":
        rows = [r for r in rows if r["violations"] or r["has_recording"]]
        cols = CSV_COLUMNS["proctoring"]
    elif report == "all":
        cols = CSV_COLUMNS["all"]
    else:
        raise HTTPException(422, "Unknown report")
    return cols, rows


@router.get("/jobs/{job_id}/export.{fmt}")
def export_doc(job_id: int, fmt: str, report: str = "leaderboard", q: str | None = None, stage: str | None = None, min_percentage: float | None = None,
               test: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """Generated documents: PDF or Excel, with the same filters as the dashboard."""
    if fmt not in ("pdf", "xlsx"):
        raise HTTPException(404, "Unknown format")
    job = _job_for(db, user, job_id)
    cols, rows = _report_table(db, job, report, q, stage, min_percentage, test)
    name = re.sub(r"[^a-z0-9]+", "-", job.title.lower()).strip("-") + f"-{report}"
    label = report.replace("_", " ").title()
    if fmt == "pdf":
        from ..services.receipts import table_pdf

        head = [c.replace("_", " ").title() for c in cols]
        data = [[("Yes" if v is True else "No" if v is False else v) for v in (r.get(c) for c in cols)] for r in rows]
        pdf = table_pdf(f"{job.title}: {label} report", f"Generated {datetime.now(timezone.utc):%d %b %Y %H:%M} UTC | {len(rows)} candidates", head, data)
        return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = label[:31]
    ws.append([c.replace("_", " ").title() for c in cols])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="111827")
    for r in rows:
        ws.append([_safe(r.get(c)) for c in cols])
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(12, min(34, max([len(str(r.get(c) or "")) for r in rows] + [len(c)]) + 2))
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


@router.get("/talent")
def talent_search(q: str | None = None, skill: str | None = None, location: str | None = None, open_to_work: bool | None = None,
                  page: int = 1, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """Search job seekers. Boosted (paid) profiles come first. Free companies see the first 5 results; a hiring plan unlocks all."""
    from ..models import Skill, UserProfile, UserSkill
    from ..services import billing

    stmt = select(User).join(UserProfile, UserProfile.user_id == User.id).where(User.role == Role.job_seeker, User.is_active.is_(True))
    if q:
        stmt = stmt.where(User.full_name.ilike(f"%{q}%") | UserProfile.headline.ilike(f"%{q}%"))
    if location:
        stmt = stmt.where(UserProfile.location.ilike(f"%{location}%"))
    if open_to_work is not None:
        stmt = stmt.where(UserProfile.open_to_work.is_(open_to_work))
    if skill:
        stmt = stmt.where(User.id.in_(select(UserSkill.user_id).join(Skill, Skill.id == UserSkill.skill_id).where(Skill.name.ilike(skill))))
    users = db.scalars(stmt).all()
    boosted = {u.id for u in users if billing.has(db, "profile_boost", user_id=u.id)}
    users.sort(key=lambda u: (u.id not in boosted, u.full_name.lower()))
    cids = billing.company_ids_of(db, user.id)
    unlocked = user.role == Role.admin or any(billing.company_has_plan(db, c) for c in cids)
    total = len(users)
    page = max(1, page)
    window = users[(page - 1) * 20: page * 20]
    if not unlocked:
        window = window[:5] if page == 1 else []
    return {"total": total, "unlocked": unlocked, "free_limit": None if unlocked else 5, "page": page,
            "results": [{"id": u.id, "name": u.full_name, "headline": u.profile.headline, "location": u.profile.location, "avatar_url": u.profile.avatar_url,
                         "open_to_work": u.profile.open_to_work, "featured": u.id in boosted} for u in window]}
