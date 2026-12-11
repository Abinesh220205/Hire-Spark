"""Recruiter-created assessment questions (per job). They are mixed into the aptitude / technical rounds
ahead of the shared bank; marks are fixed by difficulty so the 60-mark technical paper stays valid."""
import json
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import require_recruiter
from ..models import CompanyMember, Job, Question, Role, User
from ..services import code_runner

router = APIRouter(tags=["questions"])
settings = get_settings()
TECH_MARKS = {"easy": 5, "medium": 10, "hard": 15}
MAX_PER_JOB = 60
ALLOWED_SQL = re.compile(r"^\s*(create\s+table|insert\s+into)\b", re.I)


class TestCase(BaseModel):
    args: list = Field(default_factory=list)
    expected: object


class QuestionIn(BaseModel):
    kind: str = Field(pattern="^(aptitude|technical)$")
    qtype: str = Field(default="mcq", pattern="^(mcq|blank|coding|debug|sql|program)$")
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    prompt: str = Field(min_length=10, max_length=4000)
    explanation: str | None = Field(default=None, max_length=1500)
    # mcq
    options: list[str] | None = None
    correct_index: int | None = None
    # coding / debug
    language: str = Field(default="python", pattern="^(python|javascript)$")
    function_name: str | None = Field(default=None, max_length=60)
    starter_code: str | None = Field(default=None, max_length=5000)
    test_cases: list[TestCase] | None = None
    reference_solution: str | None = Field(default=None, max_length=10000)
    # fill in the blank
    accepted_answers: list[str] | None = None
    # program (stdin/stdout, any of Python/Java/JavaScript/C/C++)
    program_tests: list[dict] | None = None
    # sql
    sql_schema: str | None = Field(default=None, max_length=6000)
    expected_rows: list[list] | None = None

    @field_validator("options")
    @classmethod
    def _opts(cls, v):
        if v is not None:
            v = [o.strip() for o in v]
            if not 2 <= len(v) <= 6 or any(not o or len(o) > 300 for o in v) or len(set(v)) != len(v):
                raise ValueError("Provide 2-6 distinct, non-empty options (max 300 chars each)")
        return v

    @model_validator(mode="after")
    def _shape(self):
        if self.kind == "technical" and self.qtype in ("mcq", "blank"):
            raise ValueError("Technical questions cannot be multiple choice or fill in the blank - use coding, program, debug, web or SQL")
        if self.kind == "aptitude" and self.qtype not in ("mcq", "blank"):
            raise ValueError("Aptitude questions must be multiple choice or fill in the blank")
        if self.qtype == "blank":
            if not self.accepted_answers or not all(a.strip() for a in self.accepted_answers) or len(self.accepted_answers) > 10:
                raise ValueError("Provide 1-10 accepted answers")
            if "____" not in self.prompt:
                raise ValueError("A fill-in-the-blank question must contain a blank written as ____")
        if self.qtype == "program":
            t = self.program_tests or []
            if not 2 <= len(t) <= 20 or not all(isinstance(x.get("input"), str) and isinstance(x.get("expected"), str) for x in t):
                raise ValueError("Provide 2-20 program tests, each with string 'input' and 'expected'")
        if self.qtype == "mcq":
            if not self.options or self.correct_index is None or not 0 <= self.correct_index < len(self.options):
                raise ValueError("MCQ needs options and a valid correct_index")
        elif self.qtype in ("coding", "debug"):
            if not self.function_name or not self.function_name.isidentifier():
                raise ValueError("function_name must be a valid identifier")
            if not self.test_cases or len(self.test_cases) > 20:
                raise ValueError("Provide 1-20 test cases")
        elif self.qtype == "sql":
            if self.expected_rows is None:
                raise ValueError("SQL questions need expected_rows")
        return self


def _job_for(db: Session, user: User, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if user.role != Role.admin:
        ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id)))
        if job.company_id not in ids:
            raise HTTPException(404, "Job not found")
    return job


def _full(q: Question) -> dict:
    return {"id": q.id, "kind": q.kind, "qtype": q.qtype, "difficulty": q.difficulty, "prompt": q.prompt, "marks": q.marks,
            "options": q.options, "correct_index": q.correct_index, "explanation": q.explanation, "language": q.language,
            "function_name": q.function_name, "starter_code": q.starter_code, "test_cases": q.test_cases, "accepted": q.accepted}


@router.get("/jobs/{job_id}/questions")
def list_questions(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    _job_for(db, user, job_id)
    qs = db.scalars(select(Question).where(Question.job_id == job_id).order_by(Question.id)).all()
    tiers = {d: sum(1 for q in qs if q.kind == "technical" and q.difficulty == d) for d in TECH_MARKS}
    return {"questions": [_full(q) for q in qs],
            "summary": {"aptitude": sum(1 for q in qs if q.kind == "aptitude"), "technical_by_tier": tiers,
                        "note": "Candidates get exactly the questions you write here. Nothing is generated or picked at random."}}


@router.post("/jobs/{job_id}/questions", status_code=201)
def create_question(job_id: int, data: QuestionIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    _job_for(db, user, job_id)
    count = len(db.scalars(select(Question.id).where(Question.job_id == job_id)).all())
    if count >= MAX_PER_JOB:
        raise HTTPException(409, f"Limit of {MAX_PER_JOB} custom questions per job reached")
    fields = dict(kind=data.kind, category="custom", role_track=None, difficulty=data.difficulty, qtype=data.qtype,
                  prompt=data.prompt.strip(), explanation=data.explanation, job_id=job_id, created_by=user.id,
                  marks=1 if data.kind == "aptitude" else TECH_MARKS[data.difficulty])
    if data.qtype == "mcq":
        fields.update(options=data.options, correct_index=data.correct_index)
    elif data.qtype == "blank":
        fields.update(accepted=[a.strip() for a in data.accepted_answers or []])
    elif data.qtype == "program":
        fields.update(test_cases=[{"input": t["input"] if t["input"].endswith("\n") else t["input"] + "\n", "expected": t["expected"]}
                                  for t in data.program_tests or []])
    elif data.qtype in ("coding", "debug"):
        cases = [{"args": c.args, "expected": c.expected} for c in data.test_cases or []]
        if data.reference_solution:  # prove the tests are satisfiable before saving
            res = code_runner.run_code(data.language, data.reference_solution, data.function_name, cases)
            if res["passed"] != res["total"]:
                raise HTTPException(422, f"Your reference solution passes {res['passed']}/{res['total']} test cases"
                                         + (f" ({res['error']})" if res.get("error") else "") + ". Fix the tests or the solution.")
        fields.update(function_name=data.function_name, language=data.language, test_cases=cases,
                      starter_code=data.starter_code or ("function %s() {\n  \n}\n" % data.function_name if data.language == "javascript"
                                                         else f"def {data.function_name}():\n    pass\n"))
    else:
        schema = data.sql_schema or ""
        stmts = [s for s in schema.split(";") if s.strip()]
        if not stmts or any(not ALLOWED_SQL.match(s) for s in stmts):
            raise HTTPException(422, "sql_schema may only contain CREATE TABLE and INSERT INTO statements")
        fields.update(starter_code="-- write a single SELECT statement\n", test_cases=[{"schema": schema, "expected": data.expected_rows}])
    q = Question(**fields)
    db.add(q)
    db.commit()
    db.refresh(q)
    return _full(q)


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(question_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    q = db.get(Question, question_id)
    if not q or not q.job_id:
        raise HTTPException(404, "Question not found")
    _job_for(db, user, q.job_id)
    db.delete(q)
    db.commit()


class DraftIn(BaseModel):
    kind: str = Field(default="technical", pattern="^(aptitude|technical)$")
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    topic: str = Field(min_length=2, max_length=120)
    count: int = Field(default=3, ge=1, le=5)


@router.post("/jobs/{job_id}/questions/draft")
def draft_questions(job_id: int, data: DraftIn, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    """Ask Claude to DRAFT multiple-choice questions. Nothing is saved: the recruiter reviews and posts the ones they approve."""
    job = _job_for(db, user, job_id)
    if data.kind != "aptitude":
        raise HTTPException(422, "AI drafting is only available for aptitude questions; technical questions are written by you")
    if not settings.anthropic_api_key:
        raise HTTPException(503, "AI drafting needs ANTHROPIC_API_KEY on the server. You can still write questions by hand.")
    try:
        import anthropic

        msg = anthropic.Anthropic(api_key=settings.anthropic_api_key).messages.create(
            model="claude-sonnet-5-5", max_tokens=1800,
            messages=[{"role": "user", "content":
                       f"Write {data.count} {data.difficulty} multiple-choice {data.kind} questions about '{data.topic}' for a "
                       f"'{job.title}' role. Reply ONLY with a JSON array of objects: "
                       '{"prompt":str,"options":[4 strings],"correct_index":int,"explanation":str}. One option must be clearly correct.'}])
        items = json.loads(re.search(r"\[.*\]", msg.content[0].text, re.S).group(0))
    except Exception:
        raise HTTPException(502, "The AI service could not draft questions right now. Please try again.")
    drafts = [i for i in items if isinstance(i, dict) and isinstance(i.get("options"), list) and isinstance(i.get("correct_index"), int)
              and 0 <= i["correct_index"] < len(i["options"])]
    return {"drafts": [{"kind": data.kind, "qtype": "mcq", "difficulty": data.difficulty, **d} for d in drafts[: data.count]],
            "note": "AI-drafted. Review for accuracy before adding."}
