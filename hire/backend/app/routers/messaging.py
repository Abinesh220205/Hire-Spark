from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import SessionLocal, get_db
from ..deps import get_current_user
from ..models import Application, CompanyMember, Connection, Job, Message, Notification, Role, User, UserProfile
from ..services import prefs
from ..schemas import MessageIn
from ..security import decode_token
from ..services.notifier import manager, notify

router = APIRouter(tags=["messaging"])


def can_message(db: Session, me: User, other: User) -> bool:
    """Professionals may message accepted connections; candidates and recruiters may message each
    other once an application exists between them."""
    if me.id == other.id or other.role == Role.admin:
        return False
    conn = db.scalar(select(Connection).where(
        Connection.status == "accepted",
        or_((Connection.requester_id == me.id) & (Connection.addressee_id == other.id),
            (Connection.requester_id == other.id) & (Connection.addressee_id == me.id))))
    if conn:
        return True
    seeker, recruiter = (me, other) if me.role == Role.job_seeker else (other, me)
    if seeker.role != Role.job_seeker or recruiter.role != Role.recruiter:
        return False
    if prefs.merged(other.settings)["privacy"]["allow_messages_from"] == "connections" and other.role == Role.job_seeker and me.role != Role.recruiter:
        return False
    company_ids = set(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == recruiter.id)))
    return bool(db.scalar(select(Application.id).join(Job, Job.id == Application.job_id).where(
        Application.user_id == seeker.id, Job.company_id.in_(company_ids or {0}))))


def notify_message(db: Session, recipient_id: int, sender: User, body: str, link: str | None = None, label: str | None = None) -> None:
    """One rolling unread notification per conversation (so a busy chat does not flood the bell). Clicking opens that chat."""
    link = link or f"/messages?user={sender.id}"
    existing = db.scalar(select(Notification).where(Notification.user_id == recipient_id, Notification.kind == "message",
                                                     Notification.link == link, Notification.is_read.is_(False)))
    preview = body if len(body) <= 120 else body[:117] + "..."
    if existing:
        existing.body, existing.created_at = preview, func.now()
        return
    notify(db, recipient_id, "message", label or f"New message from {sender.full_name}", preview, link=link)


def msg_dict(m: Message) -> dict:
    return {"id": m.id, "sender_id": m.sender_id, "recipient_id": m.recipient_id, "body": m.body,
            "is_read": m.is_read, "created_at": m.created_at}


@router.get("/messages")
def conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user), with_user: int | None = None):
    if with_user:
        rows = db.scalars(select(Message).where(
            or_((Message.sender_id == user.id) & (Message.recipient_id == with_user),
                (Message.sender_id == with_user) & (Message.recipient_id == user.id))).order_by(Message.created_at, Message.id)).all()
        for m in rows:
            if m.recipient_id == user.id and not m.is_read:
                m.is_read = True
        db.query(Notification).filter(Notification.user_id == user.id, Notification.kind == "message",
                                      Notification.link == f"/messages?user={with_user}").update({"is_read": True})
        db.commit()
        return [msg_dict(m) for m in rows]
    rows = db.scalars(select(Message).where(or_(Message.sender_id == user.id, Message.recipient_id == user.id))
                      .order_by(Message.created_at.desc(), Message.id.desc())).all()
    seen, out = set(), []
    for m in rows:
        other = m.recipient_id if m.sender_id == user.id else m.sender_id
        if other in seen:
            continue
        seen.add(other)
        u = db.get(User, other)
        unread = db.scalar(select(func.count(Message.id)).where(Message.sender_id == other, Message.recipient_id == user.id, Message.is_read.is_(False)))
        prof = db.scalar(select(UserProfile).where(UserProfile.user_id == other))
        out.append({"user_id": other, "full_name": u.full_name, "avatar_url": prof.avatar_url if prof else None,
                    "last": m.body, "at": m.created_at, "unread": unread})
    return out


@router.post("/messages", status_code=201)
async def send_message(data: MessageIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    other = db.get(User, data.recipient_id)
    if not other:
        raise HTTPException(404, "Recipient not found")
    if not can_message(db, user, other):
        raise HTTPException(403, "You can only message your connections or recruiters/candidates you have applied with")
    m = Message(sender_id=user.id, recipient_id=other.id, body=data.body)
    db.add(m)
    notify_message(db, other.id, user, data.body)
    db.commit()
    db.refresh(m)
    payload = {"type": "message", **msg_dict(m), "sender_name": user.full_name}
    await manager.send(other.id, payload)
    await manager.send(user.id, payload)
    return msg_dict(m)


@router.websocket("/ws/chat")
async def ws_chat(ws: WebSocket, token: str):
    """Real-time channel: incoming chat messages + notifications are pushed here.
    Connect with ws://host/ws/chat?token=<access_token>. Clients may also send
    {"recipient_id": int, "body": str} to chat directly."""
    user_id = decode_token(token, "access")
    if user_id is None:
        await ws.close(code=4401)
        return
    await manager.connect(user_id, ws)
    try:
        while True:
            data = await ws.receive_json()
            if not isinstance(data, dict) or "body" not in data or "recipient_id" not in data:
                continue
            body = str(data["body"]).strip()[:2000]
            if not body:
                continue
            try:
                recipient_id = int(data["recipient_id"])
                with SessionLocal() as db:
                    me, other = db.get(User, user_id), db.get(User, recipient_id)
                    if not me or not other or not can_message(db, me, other):
                        await ws.send_json({"type": "error", "detail": "Not allowed to message this user"})
                        continue
                    m = Message(sender_id=me.id, recipient_id=other.id, body=body)
                    db.add(m)
                    notify_message(db, other.id, me, body)
                    db.commit()
                    db.refresh(m)
                    # build the payload while the session is still open (instances detach on close)
                    payload = {"type": "message", **msg_dict(m), "sender_name": me.full_name}
            except (ValueError, TypeError):
                await ws.send_json({"type": "error", "detail": "Invalid message"})
                continue
            await manager.send(recipient_id, payload)
            await manager.send(user_id, payload)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(user_id, ws)


def _notif(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "is_read": n.is_read, "link": n.link, "created_at": n.created_at}


@router.get("/notifications")
def notifications(unread: bool = False, kind: str | None = None, page: int = 1, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Newest first, 30 per page. `kind` filters (message, connection, follow, job_alert, application, status, interview, assessment, like, comment...)."""
    q = select(Notification).where(Notification.user_id == user.id)
    if unread:
        q = q.where(Notification.is_read.is_(False))
    if kind:
        q = q.where(Notification.kind == kind)
    rows = db.scalars(q.order_by(Notification.created_at.desc(), Notification.id.desc()).offset((max(page, 1) - 1) * 30).limit(30)).all()
    return [_notif(n) for n in rows]


@router.get("/notifications/unread-count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.is_read.is_(False))) or 0
    msgs = db.scalar(select(func.count(Message.id)).where(Message.recipient_id == user.id, Message.is_read.is_(False))) or 0
    return {"notifications": n, "messages": msgs}


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.post("/notifications/{notification_id}/read")
def read_one(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.is_read = True
    db.commit()
    return _notif(n)


@router.delete("/notifications/{notification_id}", status_code=204)
def delete_notification(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    db.delete(n)
    db.commit()
