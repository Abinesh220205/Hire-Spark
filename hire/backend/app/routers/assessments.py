import json
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user, require_recruiter, require_seeker
from ..models import (
    Application, ApplicationStatusHistory, Assessment, AssessmentAnswer, AssessmentAttempt,
    CompanyMember, Question, Role, Stage, User,
)
from pydantic import BaseModel, Field
from fastapi import Request
from ..schemas import SubmitIn, ViolationIn
from .auth import limiter
from ..services import code_runner, web_grader, windows
from ..services.notifier import notify

router = APIRouter(tags=["assessments"])
settings = get_settings()

KIND_FOR_STAGE = {Stage.aptitude: "aptitude", Stage.technical: "technical"}
NEXT_STAGE = {"aptitude": Stage.technical, "technical": Stage.ai_interview}
GRACE = timedelta(seconds=45)
VIOLATION_KINDS = {
    "tab_switch", "no_face", "multiple_faces", "phone_detected", "book_detected", "copy_paste",
    "camera_off", "mic_off", "fullscreen_exit", "right_click", "devtools", "gaze_away", "voice_detected", "noise_detected",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def ensure_assessment(db: Session, app: Application) -> Assessment | None:
    kind = KIND_FOR_STAGE.get(app.stage)
    if not kind:
        return None
    a = db.scalar(select(Assessment).where(Assessment.application_id == app.id, Assessment.kind == kind))
    if a:
        return a
    if kind == "aptitude":
        a = Assessment(application_id=app.id, kind=kind, duration_minutes=settings.aptitude_minutes,
                       pass_mark=settings.aptitude_pass_correct, total_marks=settings.aptitude_questions)
    else:
        a = Assessment(application_id=app.id, kind=kind, duration_minutes=60,
                       pass_mark=settings.technical_pass_marks, total_marks=60)
    a.due_at = _now() + timedelta(days=settings.assessment_due_days)
    db.add(a)
    db.flush()
    return a


def recruiter_questions(db: Session, job_id: int, kind: str) -> list[Question]:
    """Only the questions the recruiter wrote for this job - never random or generated ones."""
    stmt = select(Question).where(Question.job_id == job_id, Question.kind == kind)
    if kind == "technical":
        stmt = stmt.where(Question.qtype.notin_(("mcq", "blank")))
    return list(db.scalars(stmt.order_by(Question.id)))


def _public_question(q: Question) -> dict:
    d = {"id": q.id, "category": q.category, "difficulty": q.difficulty, "qtype": q.qtype, "prompt": q.prompt, "marks": q.marks,
         "language": q.language or "python"}
    if q.qtype == "mcq":
        d["options"] = q.options
    elif q.qtype == "blank":
        pass  # free-text answer; accepted answers are never sent to the browser
    elif q.qtype == "program":
        d["samples"] = [{"input": t["input"], "expected": t["expected"]} for t in (q.test_cases or [])[:2]]
        d["languages"] = {k: v for k, v in code_runner.available_languages().items()}
        d["starters"] = code_runner.STARTERS
    else:
        d["starter_code"] = q.starter_code
        if q.qtype == "sql":
            d["schema_hint"] = "Table: employees(id, name, dept, salary)"
    return d


def _attempt_summary(att: AssessmentAttempt | None) -> dict | None:
    if not att:
        return None
    return {"id": att.id, "submitted": att.submitted_at is not None, "score": att.score, "passed": att.passed,
            "terminated": att.terminated, "violations": len(att.violations or [])}


@router.get("/assessments")
def list_assessments(db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    apps = db.scalars(select(Application).where(Application.user_id == user.id)).all()
    out = []
    for app in apps:
        if app.stage not in KIND_FOR_STAGE:
            continue
        a = ensure_assessment(db, app)
        att = db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.user_id == user.id))
        out.append({
            "assessment_id": a.id, "due_at": a.due_at, "application_id": app.id, "kind": a.kind, "job_title": app.job.title,
            "company": app.job.company.name, "duration_minutes": a.duration_minutes, "pass_mark": a.pass_mark,
            "total_marks": a.total_marks, "attempt": _attempt_summary(att),
            "ready": bool(recruiter_questions(db, app.job_id, a.kind)),
            "rules": ["Camera and microphone must stay on", "No tab switching", "No phone, books or other objects",
                      "Copy/paste is disabled", f"{settings.max_proctor_violations} violations end the test automatically"],
        })
    db.commit()
    return out


def _own_assessment(db: Session, user: User, assessment_id: int) -> tuple[Assessment, Application]:
    a = db.get(Assessment, assessment_id)
    app = db.get(Application, a.application_id) if a else None
    if not a or not app or app.user_id != user.id:
        raise HTTPException(404, "Assessment not found")
    return a, app


@router.post("/assessments/{assessment_id}/start")
def start(assessment_id: int, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    a, app = _own_assessment(db, user, assessment_id)
    if KIND_FOR_STAGE.get(app.stage) != a.kind:
        raise HTTPException(409, "This assessment is not unlocked for your application yet")
    existing = db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.user_id == user.id))
    if not existing:
        why = windows.round_window_error(db, app.job_id, a.kind)
        if why:
            raise HTTPException(409, why)
    if not existing and a.due_at and _now() > _aware(a.due_at):
        raise HTTPException(409, "The deadline for this assessment has passed. Ask the recruiter for a new slot.")
    if existing:
        if existing.submitted_at:
            raise HTTPException(409, "You have already completed this assessment")
        # resume an in-progress attempt (page reload) -- timer keeps running server-side
        qs = [db.get(Question, i) for i in existing.question_ids]
        deadline = _aware(existing.started_at) + timedelta(minutes=a.duration_minutes)
        return {"attempt_id": existing.id, "deadline": deadline, "questions": [_public_question(q) for q in qs],
                "violations": len(existing.violations or []), "max_violations": settings.max_proctor_violations}

    qs = recruiter_questions(db, app.job_id, a.kind)
    if not qs:
        raise HTTPException(409, "The recruiter has not added the questions for this round yet. You will be notified when it is ready.")
    # the paper is exactly what the recruiter wrote: totals and the 50% pass mark follow from it
    a.total_marks = int(sum(q.marks for q in qs))
    a.pass_mark = -(-a.total_marks // 2)
    att = AssessmentAttempt(assessment_id=a.id, user_id=user.id, question_ids=[q.id for q in qs], violations=[])
    db.add(att)
    db.commit()
    db.refresh(att)
    deadline = _aware(att.started_at) + timedelta(minutes=a.duration_minutes)
    return {"attempt_id": att.id, "deadline": deadline, "questions": [_public_question(q) for q in qs],
            "violations": 0, "max_violations": settings.max_proctor_violations}


def _norm_blank(v: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[.,;:!?'\"`]+$", "", v.strip().lower().replace("rs.", "").replace("₹", ""))).strip()


def _blank_matches(given: str, accepted: list[str]) -> bool:
    g = _norm_blank(given)
    for a in accepted:
        n = _norm_blank(str(a))
        if g == n:
            return True
        try:
            if abs(float(g.replace(",", "")) - float(n.replace(",", ""))) < 1e-6:
                return True
        except ValueError:
            pass
    return False


def _split_program_answer(given: str) -> tuple[str, str]:
    """Program answers are sent as JSON {"language": ..., "code": ...}."""
    try:
        d = json.loads(given)
        return str(d.get("language", "python")), str(d.get("code", ""))
    except (ValueError, TypeError, AttributeError):
        return "python", given


def _grade(db: Session, att: AssessmentAttempt, a: Assessment, answers: dict[int, str | None]) -> dict:
    review, total = [], 0.0
    for qid in att.question_ids:
        q = db.get(Question, qid)
        given = answers.get(qid)
        awarded, correct, detail = 0.0, False, None
        if given not in (None, ""):
            if q.qtype == "mcq":
                try:
                    correct = int(given) == q.correct_index
                except ValueError:
                    correct = False
                awarded = float(q.marks) if correct else 0.0
            elif q.qtype == "blank":
                correct = _blank_matches(given, q.accepted or [])
                awarded = float(q.marks) if correct else 0.0
            elif q.qtype == "program":
                lang, code = _split_program_answer(given)
                detail = code_runner.run_program(lang, code, q.test_cases or [], reveal=2)
                awarded = round(q.marks * detail["passed"] / max(1, detail["total"]), 2)
                correct = detail["passed"] == detail["total"]
                detail["language"] = lang
            elif q.qtype == "web":
                detail = web_grader.grade_web(given, q.test_cases or [])
                awarded = round(q.marks * detail["passed"] / max(1, detail["total"]), 2)
                correct = detail["passed"] == detail["total"]
            elif q.qtype in ("coding", "debug"):
                detail = code_runner.run_code(q.language or "python", given, q.function_name, q.test_cases or [])
                awarded = round(q.marks * detail["passed"] / max(1, detail["total"]), 2)
                correct = detail["passed"] == detail["total"]
            elif q.qtype == "sql":
                tc = (q.test_cases or [{}])[0]
                detail = code_runner.run_sql(given, tc.get("schema", ""), tc.get("expected", []))
                awarded = float(q.marks) if detail["passed"] else 0.0
                correct = bool(detail["passed"])
        total += awarded
        existing = db.scalar(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == att.id, AssessmentAnswer.question_id == qid))
        if existing:
            existing.answer, existing.is_correct, existing.marks_awarded, existing.detail = given, correct, awarded, detail
        else:
            db.add(AssessmentAnswer(attempt_id=att.id, question_id=qid, answer=given, is_correct=correct, marks_awarded=awarded, detail=detail))
        item = {"question_id": qid, "prompt": q.prompt, "qtype": q.qtype, "your_answer": given, "correct": correct,
                "marks_awarded": awarded, "marks": q.marks, "explanation": q.explanation, "detail": detail}
        if q.qtype == "mcq":
            item["options"], item["correct_index"] = q.options, q.correct_index
        elif q.qtype == "blank":
            item["accepted"] = q.accepted
        review.append(item)
    return {"score": total, "review": review}


def _finalize(db: Session, att: AssessmentAttempt, a: Assessment, app: Application, answers: dict, terminated: bool = False) -> dict:
    graded = _grade(db, att, a, answers)
    score = graded["score"]
    passed = (not terminated) and score >= a.pass_mark
    att.score, att.passed, att.submitted_at, att.terminated = score, passed, _now(), terminated

    # the recruiter - not the score - decides who moves on, so a result never changes the stage by itself
    if terminated:
        reason = "ended due to proctoring violations"
    elif passed:
        reason = f"scored {score:g}/{a.total_marks}"
    else:
        reason = f"scored {score:g}, below the pass mark of {a.pass_mark}"
    notify(db, app.user_id, "assessment", f"{a.kind.title()} assessment submitted",
           f"Your {a.kind} assessment {reason}. The recruiter will review all candidates and let you know about the next round.",
           email=True, link="/applications")
    if app.job.posted_by:
        notify(db, app.job.posted_by, "assessment", "Candidate finished a round",
               f"{app.user.full_name} ({app.job.title}) {reason}. Tick candidates on the round board to move them forward.", link="/recruiter")
    db.add(ApplicationStatusHistory(application_id=app.id, stage=app.stage, note=f"{a.kind.title()} assessment {reason}"))
    db.commit()
    return {"attempt_id": att.id, "score": score, "total_marks": a.total_marks, "pass_mark": a.pass_mark,
            "passed": passed, "terminated": terminated, "review": graded["review"],
            "next_stage": None}


@router.post("/assessments/{assessment_id}/submit")
def submit(assessment_id: int, data: SubmitIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    a, app = _own_assessment(db, user, assessment_id)
    att = db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.user_id == user.id))
    if not att:
        raise HTTPException(404, "Start the assessment first")
    if att.submitted_at:
        raise HTTPException(409, "Already submitted")
    deadline = _aware(att.started_at) + timedelta(minutes=a.duration_minutes)
    answers = {x.question_id: x.answer for x in data.answers if x.question_id in att.question_ids}
    if _now() > deadline + GRACE:
        answers = {}  # time is enforced on the server, not only in the browser
    return _finalize(db, att, a, app, answers)


class RunIn(BaseModel):
    question_id: int
    language: str
    code: str = Field(max_length=30000)


@router.get("/assessments/languages")
def languages(_: User = Depends(require_seeker)):
    return {k: {"label": code_runner.LANGS[k]["label"], "available": ok, "starter": code_runner.STARTERS[k]}
            for k, ok in code_runner.available_languages().items()}


@router.post("/assessments/{assessment_id}/run")
@limiter.limit("40/minute")
def run_samples(request: Request, assessment_id: int, data: RunIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    """Compile/run the candidate's program against the SAMPLE tests only (hidden tests are used at submission)."""
    a, _app = _own_assessment(db, user, assessment_id)
    att = db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.user_id == user.id))
    if not att or att.submitted_at or data.question_id not in att.question_ids:
        raise HTTPException(409, "No active attempt for this question")
    q = db.get(Question, data.question_id)
    if not q or q.qtype != "program":
        raise HTTPException(422, "Only programming questions can be run")
    res = code_runner.run_program(data.language, data.code, (q.test_cases or [])[:2], reveal=2)
    return {"passed": res["passed"], "total": res["total"], "error": res["error"], "results": res["results"]}


@router.post("/assessments/attempts/{attempt_id}/violation")
def log_violation(attempt_id: int, v: ViolationIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    att = db.get(AssessmentAttempt, attempt_id)
    if not att or att.user_id != user.id:
        raise HTTPException(404, "Attempt not found")
    if att.submitted_at:
        return {"terminated": att.terminated, "count": len(att.violations or [])}
    if v.kind not in VIOLATION_KINDS:
        raise HTTPException(422, "Unknown violation type")
    log = list(att.violations or [])
    log.append({"kind": v.kind, "detail": v.detail, "at": _now().isoformat()})
    att.violations = log  # reassign so JSON change is tracked
    terminate = len(log) >= settings.max_proctor_violations
    db.commit()
    return {"count": len(log), "max": settings.max_proctor_violations, "terminated": False, "should_terminate": terminate}


@router.post("/assessments/attempts/{attempt_id}/terminate")
def terminate(attempt_id: int, data: SubmitIn, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    att = db.get(AssessmentAttempt, attempt_id)
    if not att or att.user_id != user.id:
        raise HTTPException(404, "Attempt not found")
    if att.submitted_at:
        raise HTTPException(409, "Already submitted")
    if len(att.violations or []) < settings.max_proctor_violations:
        raise HTTPException(409, "Violation limit not reached")
    a = db.get(Assessment, att.assessment_id)
    app = db.get(Application, a.application_id)
    return _finalize(db, att, a, app, {x.question_id: x.answer for x in data.answers}, terminated=True)


@router.get("/assessments/applications/{application_id}/report")
def recruiter_report(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    app = db.get(Application, application_id)
    if not app:
        raise HTTPException(404, "Application not found")
    if user.role != Role.admin:
        ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
        if app.job.company_id not in ids:
            raise HTTPException(404, "Application not found")
    rows = []
    for a in db.scalars(select(Assessment).where(Assessment.application_id == app.id)):
        for att in db.scalars(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id == a.id)):
            rows.append({"attempt_id": att.id, "kind": a.kind, "score": att.score, "pass_mark": a.pass_mark, "total": a.total_marks,
                         "passed": att.passed, "terminated": att.terminated, "violations": att.violations})
    return rows


@router.patch("/assessments/applications/{application_id}/allow-retake")
def allow_retake(application_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """Recruiter decision: let a candidate who failed an assessment try again (new questions)."""
    app = db.get(Application, application_id)
    if not app:
        raise HTTPException(404, "Application not found")
    if user.role != Role.admin:
        ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
        if app.job.company_id not in ids:
            raise HTTPException(404, "Application not found")
    kind = KIND_FOR_STAGE.get(app.stage)
    a = db.scalar(select(Assessment).where(Assessment.application_id == app.id, Assessment.kind == kind)) if kind else None
    att = db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id == a.id)) if a else None
    if not att or not att.submitted_at or att.passed:
        raise HTTPException(409, "No failed attempt to reset")
    db.delete(att)
    a.due_at = _now() + timedelta(days=settings.assessment_due_days)
    a.reminded = False
    notify(db, app.user_id, "assessment", "Retake granted", f"You may retake the {kind} assessment for {app.job.title}. New deadline: {a.due_at:%d %b %Y}.", email=True)
    db.commit()
    return {"ok": True}
