from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .models import EmploymentType, ExperienceLevel, Role, Stage, WorkMode


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=2, max_length=150)
    role: Role = Role.job_seeker
    company_name: str | None = None  # recruiters


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: Role


# ---------- profile ----------
class ProfileUpdate(BaseModel):
    full_name: str | None = None
    headline: str | None = None
    about: str | None = None
    location: str | None = None
    portfolio_url: str | None = None
    github_url: str | None = None
    linkedin_url: str | None = None
    skills: list[str] | None = None
    open_to_work: bool | None = None
    languages: list[str] | None = Field(None, max_length=10)
    accent: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    phone: str | None = Field(None, max_length=30)


class EducationIn(BaseModel):
    institution: str = Field(min_length=2, max_length=200)
    degree: str = Field(min_length=2, max_length=150)
    field: str | None = Field(None, max_length=150)
    start_year: int | None = Field(None, ge=1950, le=2100)
    end_year: int | None = Field(None, ge=1950, le=2100)
    grade_type: str | None = Field(None, pattern="^(percentage|cgpa)$")
    score: float | None = Field(None, ge=0)
    grade_max: float | None = None  # CGPA scale (4, 5 or 10)

    @model_validator(mode="after")
    def _check_grade(self):
        if self.start_year and self.end_year and self.end_year < self.start_year:
            raise ValueError("End year cannot be before the start year")
        if self.score is not None:
            if not self.grade_type:
                raise ValueError("Choose whether the score is a percentage or a CGPA")
            if self.grade_type == "percentage":
                if self.score > 100:
                    raise ValueError("A percentage cannot be above 100")
                self.grade_max = 100
            else:
                self.grade_max = self.grade_max or 10
                if self.grade_max not in (4, 5, 10):
                    raise ValueError("CGPA scale must be 4, 5 or 10")
                if self.score > self.grade_max:
                    raise ValueError(f"CGPA cannot be above {self.grade_max:g}")
        else:
            self.grade_type = self.grade_max = None
        return self


class ExperienceIn(BaseModel):
    company: str
    title: str
    description: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class ProjectIn(BaseModel):
    title: str
    description: str | None = None
    url: str | None = None


def _media_url(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    if not (v.startswith("/files/") or v.startswith("https://") or v.startswith("http://")):
        raise ValueError("Use an uploaded file or an https:// link")
    return v[:500]


class FeaturedIn(BaseModel):
    """A highlighted item on the profile: text plus an optional photo, video or link."""
    title: str = Field(min_length=2, max_length=120)
    text: str | None = Field(None, max_length=2000)
    image_url: str | None = None
    video_url: str | None = None
    link_url: str | None = None
    position: int = Field(0, ge=0, le=99)

    _urls = field_validator("image_url", "video_url", "link_url")(lambda cls, v: _media_url(v))


class ServiceIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(None, max_length=2000)
    price_text: str | None = Field(None, max_length=60)
    link_url: str | None = None

    _url = field_validator("link_url")(lambda cls, v: _media_url(v))


class CertificationIn(BaseModel):
    name: str
    issuer: str | None = None
    year: int | None = None


# ---------- companies / jobs ----------
class CompanyOut(ORM):
    id: int
    name: str
    industry: str | None
    description: str | None
    website: str | None
    location: str | None
    employee_count: str | None
    culture: str | None
    logo_color: str | None
    is_verified: bool
    is_sample: bool
    tagline: str | None = None
    founded_year: int | None = None
    specialties: list[str] | None = None
    benefits: list[str] | None = None
    cover_url: str | None = None
    logo_url: str | None = None
    is_platform: bool = False


class CompanyIn(BaseModel):
    name: str
    industry: str | None = None
    description: str | None = None
    website: str | None = None
    location: str | None = None
    employee_count: str | None = None
    culture: str | None = None
    tagline: str | None = Field(None, max_length=200)
    founded_year: int | None = Field(None, ge=1800, le=2100)
    specialties: list[str] | None = Field(None, max_length=15)
    benefits: list[str] | None = Field(None, max_length=15)
    logo_color: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")


class JobIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=20)
    location: str
    work_mode: WorkMode = WorkMode.onsite
    employment_type: EmploymentType = EmploymentType.full_time
    experience_level: ExperienceLevel = ExperienceLevel.fresher
    min_experience_years: float = 0
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str = "INR"
    role_track: str = "Software Engineer"
    skills: list[str] = []
    company_id: int | None = None
    vacancies: int = Field(default=1, ge=1, le=10000)
    apply_start: datetime | None = None
    apply_deadline: datetime | None = None
    interview_mode: str = Field(default="online", pattern="^(online|onsite|both)$")

    @model_validator(mode="after")
    def _window(self):
        if self.apply_start and self.apply_deadline and self.apply_deadline <= self.apply_start:
            raise ValueError("apply_deadline must be after apply_start")
        return self


class JobOut(ORM):
    id: int
    title: str
    description: str
    location: str
    work_mode: WorkMode
    employment_type: EmploymentType
    experience_level: ExperienceLevel
    min_experience_years: float
    salary_min: int | None
    salary_max: int | None
    salary_currency: str
    role_track: str
    is_active: bool
    is_sample: bool
    created_at: datetime
    company: CompanyOut
    skills: list[str] = []
    saved: bool = False
    applicants: int = 0
    vacancies: int = 1
    vacancies_left: int = 1
    apply_start: datetime | None = None
    apply_deadline: datetime | None = None
    apply_status: str = "open"  # open | upcoming | expired
    interview_mode: str = "online"

    @field_validator("skills", mode="before")
    @classmethod
    def _skill_names(cls, v):
        return [getattr(x, "skill", x).name if hasattr(getattr(x, "skill", x), "name") else x for x in v]


class JobPage(BaseModel):
    items: list[JobOut]
    total: int
    page: int
    page_size: int


# ---------- applications ----------
class ApplicationOut(ORM):
    id: int
    job_id: int
    stage: Stage
    ats_score: float | None
    ats_result: dict | None
    recruiter_feedback: str | None
    created_at: datetime
    updated_at: datetime
    job: JobOut
    history: list[dict] = []


class StatusUpdate(BaseModel):
    stage: Stage
    note: str | None = None


# ---------- assessments ----------
class AnswerIn(BaseModel):
    question_id: int
    answer: str | None = None


class SubmitIn(BaseModel):
    answers: list[AnswerIn]


class ViolationIn(BaseModel):
    kind: str  # tab_switch | no_face | multiple_faces | phone_detected | book_detected | copy_paste | camera_off | mic_off | fullscreen_exit
    detail: str | None = None


# ---------- social ----------
class PostIn(BaseModel):
    content: str = Field(min_length=1, max_length=3000)
    image_url: str | None = None
    link_url: str | None = None
    video_url: str | None = None


class CommentIn(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


class MessageIn(BaseModel):
    recipient_id: int
    body: str = Field(min_length=1, max_length=2000)


class ReportIn(BaseModel):
    target_type: str
    target_id: int
    reason: str = Field(min_length=5)
