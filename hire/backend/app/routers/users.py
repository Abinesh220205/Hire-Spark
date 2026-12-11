import io
import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Certification, Comment, Company, CompanyMember, Connection, Education, Experience, Follow, Like, Post, Project, ProfileFeatured,
    ProfileService, ProfileView, Resume, Role, Skill, User, UserProfile, UserSkill,
)
from ..schemas import (
    CertificationIn, EducationIn, ExperienceIn, FeaturedIn, ProfileUpdate, ProjectIn, ServiceIn,
)
from ..services import billing, prefs
from ..services.company import company_card
from ..services.resume_parser import extract_text, parse_resume, validate_resume_upload
from ..services.storage import get_storage
from .network import conn_status

router = APIRouter(tags=["users"])
settings = get_settings()


def resume_response(resume: Resume) -> Response:
    data = get_storage().read(resume.stored_path)
    media = "application/pdf" if resume.filename.lower().endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    safe = re.sub(r'[^\w.\- ]', "_", resume.filename)
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{safe}"'})


IMAGE_TYPES = {b"\xff\xd8\xff": "jpg", b"\x89PNG": "png", b"RIFF": "webp", b"GIF8": "gif"}


def save_image(content: bytes) -> str:
    """Validate (magic bytes + Pillow decode), strip metadata by re-encoding, store, return public path."""
    if not content or len(content) > settings.max_image_mb * 1024 * 1024:
        raise HTTPException(413, f"Image must be smaller than {settings.max_image_mb} MB")
    if not any(content.startswith(m) for m in IMAGE_TYPES):
        raise HTTPException(400, "Only JPG, PNG, WEBP or GIF images are allowed")
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(content))
        img.verify()
        img = Image.open(io.BytesIO(content)).convert("RGB")
        img.thumbnail((1600, 1600))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=88)
    except Exception:
        raise HTTPException(400, "Could not read that image") from None
    name = f"{uuid.uuid4().hex}.jpg"
    get_storage().save(f"images/{name}", buf.getvalue(), "image/jpeg")
    return f"/files/images/{name}"


@router.get("/files/images/{name}", include_in_schema=True)
def serve_image(name: str):
    """Public (avatars, covers and post images are not private)."""
    if not re.fullmatch(r"[0-9a-f]{32}\.jpg", name):
        raise HTTPException(404, "Not found")
    st = get_storage()
    if not st.exists(f"images/{name}"):
        raise HTTPException(404, "Not found")
    return Response(st.read(f"images/{name}"), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@router.post("/users/me/avatar")
async def upload_avatar(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    url = save_image(await file.read())
    if not user.profile:
        user.profile = UserProfile()
    user.profile.avatar_url = url
    db.commit()
    return {"avatar_url": url}


@router.post("/users/me/cover")
async def upload_cover(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    url = save_image(await file.read())
    if not user.profile:
        user.profile = UserProfile()
    user.profile.cover_url = url
    db.commit()
    return {"cover_url": url}


@router.post("/posts/image")
async def upload_post_image(file: UploadFile = File(...), _: User = Depends(get_current_user)):
    return {"url": save_image(await file.read())}


def _get_or_create_skill(db: Session, name: str) -> Skill:
    name = name.strip()
    skill = db.scalar(select(Skill).where(func.lower(Skill.name) == name.lower()))
    if not skill:
        skill = Skill(name=name)
        db.add(skill)
        db.flush()
    return skill


SECTIONS = {"education": (Education, EducationIn), "experience": (Experience, ExperienceIn),
            "projects": (Project, ProjectIn), "certifications": (Certification, CertificationIn),
            "featured_items": (ProfileFeatured, FeaturedIn), "services": (ProfileService, ServiceIn)}


def _row(obj) -> dict:
    d = {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
    if isinstance(obj, Education) and obj.score is not None:
        d["score_label"] = f"{obj.score:g}%" if obj.grade_type == "percentage" else f"{obj.score:g} / {obj.grade_max or 10:g} CGPA"
    return d


def _sections(db: Session, user_id: int) -> dict:
    return {k: [_row(x) for x in db.scalars(select(m).where(m.user_id == user_id).order_by(m.id))] for k, (m, _) in SECTIONS.items()}


def profile_strength(d: dict, has_resume: bool) -> dict:
    checks = [("Add a profile photo", bool(d["avatar_url"]), 10), ("Write a headline", bool(d["headline"]), 10),
              ("Write an About summary (50+ characters)", len(d["about"] or "") >= 50, 15), ("Add your location", bool(d["location"]), 5),
              ("Add at least 3 skills", len(d["skills"]) >= 3, 15), ("Add your education with marks / CGPA", any(e.get("score") is not None for e in d["education"]), 15),
              ("Add a project", bool(d["projects"]), 10), ("Add experience or an internship", bool(d["experience"]), 10), ("Upload a resume", has_resume, 10)]
    return {"percent": sum(w for _, ok, w in checks if ok), "todo": [t for t, ok, _ in checks if not ok]}


def profile_dict(db: Session, user: User) -> dict:
    p = user.profile
    skills = db.scalars(
        select(Skill.name).join(UserSkill, UserSkill.skill_id == Skill.id).where(UserSkill.user_id == user.id)
    ).all()
    conns = db.scalar(
        select(func.count(Connection.id)).where(
            Connection.status == "accepted",
            (Connection.requester_id == user.id) | (Connection.addressee_id == user.id),
        )
    )
    resumes = db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc())).all()
    company = None
    if user.role == Role.recruiter:
        cid = db.scalar(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id))
        c = db.get(Company, cid) if cid else None
        if c:
            company = company_card(db, c, user.id)
    out = {
        "id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role,
        "avatar_url": p.avatar_url if p else None, "cover_url": p.cover_url if p else None,
        "headline": p.headline if p else None, "about": p.about if p else None,
        "location": p.location if p else None, "portfolio_url": p.portfolio_url if p else None,
        "github_url": p.github_url if p else None, "linkedin_url": p.linkedin_url if p else None,
        "open_to_work": bool(p and p.open_to_work), "languages": (p.languages if p else None) or [], "accent": p.accent if p else None,
        "phone": p.phone if p else None,
        "skills": skills, **_sections(db, user.id),
        "resumes": [{"id": r.id, "filename": r.filename, "created_at": r.created_at, "skills": (r.parsed or {}).get("skills", [])} for r in resumes],
        "connections": conns,
        "followers": db.scalar(select(func.count(Follow.id)).where(Follow.followee_id == user.id)) or 0,
        "following": db.scalar(select(func.count(Follow.id)).where(Follow.follower_id == user.id)) or 0,
        "company": company,
        "featured": billing.has(db, "profile_boost", user_id=user.id),
        "member_since": user.created_at,
    }
    out["strength"] = profile_strength(out, bool(resumes))
    return out


@router.get("/users/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_dict(db, user)


@router.put("/users/me")
def update_me(data: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.profile:
        user.profile = UserProfile()
    payload = data.model_dump(exclude_unset=True)
    if "full_name" in payload and payload["full_name"]:
        user.full_name = payload.pop("full_name")
    skills = payload.pop("skills", None)
    for k, v in payload.items():
        setattr(user.profile, k, v)
    if skills is not None:
        db.query(UserSkill).filter(UserSkill.user_id == user.id).delete()
        for s in {x.strip() for x in skills if x.strip()}:
            db.add(UserSkill(user_id=user.id, skill_id=_get_or_create_skill(db, s).id))
    db.commit()
    return me(user, db)


def _register_section(name: str, model, schema) -> None:
    def add(data: schema, user: User = Depends(get_current_user), db: Session = Depends(get_db)):  # type: ignore[valid-type]
        obj = model(user_id=user.id, **data.model_dump())
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return _row(obj)

    def edit(item_id: int, data: schema, user: User = Depends(get_current_user), db: Session = Depends(get_db)):  # type: ignore[valid-type]
        obj = db.get(model, item_id)
        if not obj or obj.user_id != user.id:
            raise HTTPException(404, "Not found")
        for k, v in data.model_dump().items():
            setattr(obj, k, v)
        db.commit()
        return _row(obj)

    def remove(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
        obj = db.get(model, item_id)
        if not obj or obj.user_id != user.id:
            raise HTTPException(404, "Not found")
        db.delete(obj)
        db.commit()

    router.add_api_route(f"/users/me/{name}", add, methods=["POST"], status_code=201, name=f"add_{name}")
    router.add_api_route(f"/users/me/{name}/{{item_id}}", edit, methods=["PUT"], name=f"edit_{name}")
    router.add_api_route(f"/users/me/{name}/{{item_id}}", remove, methods=["DELETE"], status_code=204, name=f"delete_{name}")


for _name, (_model, _schema) in SECTIONS.items():
    _register_section(_name, _model, _schema)


@router.post("/users/me/resume", status_code=201)
async def upload_resume(
    file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    content = await file.read()
    ext = validate_resume_upload(file, content)
    text = extract_text(content, ext)
    parsed = parse_resume(text)

    key = f"resumes/{uuid.uuid4().hex}{ext}"  # never trust the client filename for the storage key
    get_storage().save(key, content, "application/pdf" if ext == ".pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

    db.query(Resume).filter(Resume.user_id == user.id).update({"is_primary": False})
    resume = Resume(
        user_id=user.id, filename=(file.filename or f"resume{ext}")[:255], stored_path=key,
        text_content=text, parsed=parsed, is_primary=True,
    )
    db.add(resume)
    # keep the profile's skills in sync with what the resume actually contains
    have = set(db.scalars(select(UserSkill.skill_id).where(UserSkill.user_id == user.id)))
    for name in parsed["skills"]:
        sk = _get_or_create_skill(db, name)
        if sk.id not in have:
            db.add(UserSkill(user_id=user.id, skill_id=sk.id))
            have.add(sk.id)
    db.commit()
    db.refresh(resume)
    return {"id": resume.id, "filename": resume.filename, "parsed": parsed}


@router.get("/users/me/resume/{resume_id}")
def download_resume(resume_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.get(Resume, resume_id)
    if not resume or resume.user_id != user.id:
        raise HTTPException(404, "Resume not found")
    return resume_response(resume)


def _viewer_company(db: Session, viewer: User) -> int | None:
    return db.scalar(select(CompanyMember.company_id).where(CompanyMember.user_id == viewer.id)) if viewer.role == Role.recruiter else None


def record_view(db: Session, viewer: User, profile_user: User) -> None:
    if viewer.id == profile_user.id or viewer.role == Role.admin:
        return
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not db.scalar(select(ProfileView.id).where(ProfileView.viewer_id == viewer.id, ProfileView.profile_id == profile_user.id, ProfileView.day == day)):
        db.add(ProfileView(viewer_id=viewer.id, profile_id=profile_user.id, day=day, company_id=_viewer_company(db, viewer)))


@router.get("/users/me/views")
def my_profile_views(days: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everyone sees the totals; the named list (people and companies) is a paid feature (product `profile_insights`)."""
    days = max(1, min(days, 90))
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(select(ProfileView).where(ProfileView.profile_id == user.id, ProfileView.created_at >= since).order_by(ProfileView.id.desc())).all()
    unlocked = billing.has(db, "profile_insights", user_id=user.id)
    series: dict[str, int] = {}
    for r in rows:
        series[r.day] = series.get(r.day, 0) + 1
    companies = {r.company_id for r in rows if r.company_id}
    out = {"days": days, "total": len(rows), "companies": len(companies), "recruiters": sum(1 for r in rows if r.company_id),
           "series": [{"day": d, "views": n} for d, n in sorted(series.items())], "unlocked": unlocked, "viewers": []}
    if unlocked:
        for r in rows[:50]:
            v = db.get(User, r.viewer_id)
            vp = v.profile if v else None
            private = not prefs.merged(v.settings)["privacy"]["show_viewer_identity"] if v else True
            c = db.get(Company, r.company_id) if r.company_id else None
            out["viewers"].append({"user_id": None if private else v.id, "full_name": "Someone (private mode)" if private else v.full_name,
                                   "headline": None if private else (vp.headline if vp else None), "avatar_url": None if private else (vp.avatar_url if vp else None),
                                   "company": {"id": c.id, "name": c.name} if c and not private else None, "at": r.created_at})
    return out


@router.get("/users/{user_id}/activity")
def user_activity(user_id: int, kind: str = "posts", db: Session = Depends(get_db), viewer: User = Depends(get_current_user)):
    """Profile 'Activity': the person's posts, comments or likes (respects a connections-only profile)."""
    from .social import post_dict

    user = db.get(User, user_id)
    if not user or user.role == Role.admin or not user.is_active:
        raise HTTPException(404, "User not found")
    if kind not in ("posts", "comments", "likes"):
        raise HTTPException(422, "kind must be posts, comments or likes")
    if user.id != viewer.id and prefs.merged(user.settings)["privacy"]["profile_visibility"] == "connections" \
            and conn_status(db, viewer.id, user.id) != "connected" and viewer.role not in (Role.recruiter, Role.admin):
        return {"items": [], "limited": True}
    if kind == "posts":
        posts = db.scalars(select(Post).where(Post.author_id == user.id).order_by(Post.created_at.desc()).limit(20)).all()
        return {"items": [{"type": "post", "at": p.created_at, "post": post_dict(db, p, viewer)} for p in posts], "limited": False}
    if kind == "comments":
        rows = db.execute(select(Comment, Post).join(Post, Post.id == Comment.post_id).where(Comment.author_id == user.id)
                          .order_by(Comment.created_at.desc()).limit(20)).all()
        return {"items": [{"type": "comment", "at": c.created_at, "text": c.content, "post": {"id": p.id, "content": p.content[:160], "url": f"/feed?post={p.id}"}} for c, p in rows], "limited": False}
    rows = db.execute(select(Like, Post).join(Post, Post.id == Like.post_id).where(Like.user_id == user.id).order_by(Like.id.desc()).limit(20)).all()
    return {"items": [{"type": "like", "post": {"id": p.id, "content": p.content[:160], "url": f"/feed?post={p.id}"}} for _l, p in rows], "limited": False}


@router.get("/users/{user_id}")
def public_profile(user_id: int, viewer: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user or user.role == Role.admin or not user.is_active:
        raise HTTPException(404, "User not found")
    if user.id == viewer.id:
        return {**profile_dict(db, user), "is_me": True}
    status = conn_status(db, viewer.id, user.id)
    private = prefs.merged(user.settings)["privacy"]["profile_visibility"] == "connections"
    p = user.profile
    base = {"id": user.id, "full_name": user.full_name, "role": user.role, "headline": p.headline if p else None,
            "avatar_url": p.avatar_url if p else None, "cover_url": p.cover_url if p else None, "accent": p.accent if p else None,
            "connection_status": status, "following": bool(db.scalar(select(Follow.id).where(Follow.follower_id == viewer.id, Follow.followee_id == user.id))), "is_me": False}
    if private and status != "connected" and viewer.role not in (Role.recruiter, Role.admin):
        return {**base, "limited": True}  # name, headline and photo only until you connect
    record_view(db, viewer, user)
    db.commit()
    data = profile_dict(db, user)
    for k in ("email", "resumes", "phone", "strength"):
        data.pop(k, None)
    mine = set(db.scalars(select(Connection.addressee_id).where(Connection.requester_id == viewer.id, Connection.status == "accepted"))) | \
        set(db.scalars(select(Connection.requester_id).where(Connection.addressee_id == viewer.id, Connection.status == "accepted")))
    theirs = set(db.scalars(select(Connection.addressee_id).where(Connection.requester_id == user.id, Connection.status == "accepted"))) | \
        set(db.scalars(select(Connection.requester_id).where(Connection.addressee_id == user.id, Connection.status == "accepted")))
    return {**data, **base, "limited": False, "mutual_connections": len(mine & theirs),
            "show_followers": prefs.merged(user.settings)["privacy"]["show_followers"]}


