"""Video: proctoring recordings (candidate -> recruiter) and video posts in the feed."""
import re
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin, require_recruiter, require_seeker
from ..models import Application, Assessment, AssessmentAttempt, Interview, Recording, User
from ..services.storage import get_storage
from .interviews import _recruiter_app

router = APIRouter(tags=["media"])

MAX_CHUNK_BYTES = 6 * 1024 * 1024
MAX_CHUNKS = 900  # ~ 2.5 h at 10 s chunks
MAX_VIDEO_BYTES = 40 * 1024 * 1024
EBML = b"\x1a\x45\xdf\xa3"  # WebM / Matroska magic (first chunk of every recording)


def _owned_target(db: Session, user: User, kind: str, ref_id: int) -> None:
    if kind == "assessment":
        att = db.get(AssessmentAttempt, ref_id)
        if not att or att.user_id != user.id:
            raise HTTPException(404, "Attempt not found")
    elif kind == "interview":
        iv = db.get(Interview, ref_id)
        app = db.get(Application, iv.application_id) if iv else None
        if not iv or app.user_id != user.id:
            raise HTTPException(404, "Interview not found")
    else:
        raise HTTPException(404, "Unknown recording type")


async def _save_chunk(request: Request, db: Session, user: User, kind: str, ref_id: int, seq: int) -> dict:
    _owned_target(db, user, kind, ref_id)
    if not 0 <= seq < MAX_CHUNKS:
        raise HTTPException(422, "Bad chunk number")
    declared = int(request.headers.get("content-length") or 0)
    if declared > MAX_CHUNK_BYTES:
        raise HTTPException(413, "Chunk too large")
    body = await request.body()
    if not body or len(body) > MAX_CHUNK_BYTES:
        raise HTTPException(413 if body else 422, "Empty or oversized chunk")
    if seq == 0 and not body.startswith(EBML):
        raise HTTPException(415, "Recordings must be WebM video")
    if db.scalar(select(Recording.id).where(Recording.kind == kind, Recording.ref_id == ref_id, Recording.seq == seq)):
        return {"ok": True, "duplicate": True}
    key = f"recordings/{kind}/{ref_id}/{seq:05d}.part"
    get_storage().save(key, body, "video/webm")
    db.add(Recording(kind=kind, ref_id=ref_id, user_id=user.id, seq=seq, stored_path=key, size_bytes=len(body)))
    db.commit()
    return {"ok": True}


@router.post("/assessments/attempts/{attempt_id}/recording")
async def assessment_chunk(attempt_id: int, seq: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    return await _save_chunk(request, db, user, "assessment", attempt_id, seq)


@router.post("/interviews/{interview_id}/recording")
async def interview_chunk(interview_id: int, seq: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_seeker)):
    return await _save_chunk(request, db, user, "interview", interview_id, seq)


def _recruiter_target(db: Session, user: User, kind: str, ref_id: int) -> None:
    if kind == "assessment":
        att = db.get(AssessmentAttempt, ref_id)
        a = db.get(Assessment, att.assessment_id) if att else None
        if not a:
            raise HTTPException(404, "Recording not found")
        _recruiter_app(db, user, a.application_id)
    elif kind == "interview":
        iv = db.get(Interview, ref_id)
        if not iv:
            raise HTTPException(404, "Recording not found")
        _recruiter_app(db, user, iv.application_id)
    else:
        raise HTTPException(404, "Recording not found")


@router.get("/recruiter/recordings/{kind}/{ref_id}")
def recording_info(kind: str, ref_id: int, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    _recruiter_target(db, user, kind, ref_id)
    n, size = db.execute(select(func.count(Recording.id), func.coalesce(func.sum(Recording.size_bytes), 0))
                         .where(Recording.kind == kind, Recording.ref_id == ref_id)).one()
    return {"available": n > 0, "chunks": n, "size_bytes": int(size),
            "url": f"/recruiter/recordings/{kind}/{ref_id}/video" if n else None}


@router.get("/recruiter/recordings/{kind}/{ref_id}/video")
def recording_video(kind: str, ref_id: int, download: bool = False, db: Session = Depends(get_db), user: User = Depends(require_recruiter)):
    _recruiter_target(db, user, kind, ref_id)
    rows = db.scalars(select(Recording).where(Recording.kind == kind, Recording.ref_id == ref_id).order_by(Recording.seq)).all()
    if not rows:
        raise HTTPException(404, "No recording was uploaded")
    st = get_storage()
    data = b"".join(st.read(r.stored_path) for r in rows)
    headers = {"Cache-Control": "private, no-store"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{kind}-{ref_id}.webm"'
    return Response(data, media_type="video/webm", headers=headers)


# ---------------- feed videos ----------------
def _video_ext(b: bytes) -> str | None:
    if b.startswith(EBML):
        return "webm"
    if b[4:8] == b"ftyp":
        return "mp4"
    return None


ADMIN_VIDEO_BYTES = 150 * 1024 * 1024


async def save_video(file: UploadFile, limit: int = MAX_VIDEO_BYTES) -> str:
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"Video must be smaller than {limit // (1024 * 1024)} MB")
    ext = _video_ext(content[:12])
    if not ext:
        raise HTTPException(400, "Only MP4 or WebM videos are allowed")
    name = f"{uuid.uuid4().hex}.{ext}"
    get_storage().save(f"videos/{name}", content, f"video/{ext}")
    return f"/files/videos/{name}"


@router.post("/posts/video")
async def upload_post_video(file: UploadFile = File(...), _: User = Depends(get_current_user)):
    return {"url": await save_video(file)}


@router.post("/admin/media/video")
async def admin_upload_video(file: UploadFile = File(...), _: User = Depends(require_admin)):
    """Course module videos, career-guidance videos and video ads (up to 150 MB, MP4 or WebM)."""
    return {"url": await save_video(file, ADMIN_VIDEO_BYTES)}


@router.post("/admin/media/image")
async def admin_upload_image(file: UploadFile = File(...), _: User = Depends(require_admin)):
    from .users import save_image

    return {"url": save_image(await file.read())}


@router.get("/files/videos/{name}")
def serve_video(name: str):
    m = re.fullmatch(r"[0-9a-f]{32}\.(mp4|webm)", name)
    st = get_storage()
    if not m or not st.exists(f"videos/{name}"):
        raise HTTPException(404, "Not found")
    return Response(st.read(f"videos/{name}"), media_type=f"video/{m.group(1)}", headers={"Cache-Control": "public, max-age=86400"})
