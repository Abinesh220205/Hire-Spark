"""Group chats between connections."""
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import ChatGroup, ChatGroupMember, Connection, GroupMessage, Notification, Role, User, UserProfile
from ..services.notifier import manager
from .messaging import notify_message

router = APIRouter(prefix="/groups", tags=["groups"])
MAX_MEMBERS = 50


class GroupIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    member_ids: list[int] = Field(min_length=1, max_length=MAX_MEMBERS - 1)


class RenameIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class AddMembersIn(BaseModel):
    user_ids: list[int] = Field(min_length=1, max_length=MAX_MEMBERS)


class GroupMsgIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def _connected(db: Session, a: int, b: int) -> bool:
    return bool(db.scalar(select(Connection.id).where(
        Connection.status == "accepted",
        or_((Connection.requester_id == a) & (Connection.addressee_id == b), (Connection.requester_id == b) & (Connection.addressee_id == a)))))


def _member(db: Session, group_id: int, user_id: int) -> ChatGroupMember | None:
    return db.scalar(select(ChatGroupMember).where(ChatGroupMember.group_id == group_id, ChatGroupMember.user_id == user_id))


def _my_group(db: Session, group_id: int, user: User) -> tuple[ChatGroup, ChatGroupMember]:
    g, m = db.get(ChatGroup, group_id), _member(db, group_id, user.id)
    if not g or not m:
        raise HTTPException(404, "Group not found")  # non-members cannot tell it exists
    return g, m


def _msg(m: GroupMessage, name: str | None) -> dict:
    return {"id": m.id, "group_id": m.group_id, "sender_id": m.sender_id, "sender_name": name, "body": m.body, "created_at": m.created_at}


def _members(db: Session, group_id: int) -> list[dict]:
    out = []
    for cm in db.scalars(select(ChatGroupMember).where(ChatGroupMember.group_id == group_id).order_by(ChatGroupMember.id)):
        u = db.get(User, cm.user_id)
        p = db.scalar(select(UserProfile).where(UserProfile.user_id == cm.user_id))
        out.append({"user_id": cm.user_id, "full_name": u.full_name, "role": cm.role, "avatar_url": p.avatar_url if p else None})
    return out


@router.post("", status_code=201)
def create_group(data: GroupIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ids = list(dict.fromkeys(i for i in data.member_ids if i != user.id))
    if not ids:
        raise HTTPException(422, "Pick at least one other person")
    for uid in ids:
        u = db.get(User, uid)
        if not u or u.role == Role.admin or not u.is_active or not _connected(db, user.id, uid):
            raise HTTPException(422, "You can only add people you are connected with")
    g = ChatGroup(name=data.name.strip(), created_by=user.id)
    db.add(g)
    db.flush()
    db.add(ChatGroupMember(group_id=g.id, user_id=user.id, role="admin"))
    for uid in ids:
        db.add(ChatGroupMember(group_id=g.id, user_id=uid))
    sys = GroupMessage(group_id=g.id, sender_id=None, body=f"{user.full_name} created the group")
    db.add(sys)
    db.commit()
    return {"id": g.id, "name": g.name, "members": _members(db, g.id)}


@router.get("")
def my_groups(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    out = []
    for cm in db.scalars(select(ChatGroupMember).where(ChatGroupMember.user_id == user.id)):
        g = db.get(ChatGroup, cm.group_id)
        last = db.scalar(select(GroupMessage).where(GroupMessage.group_id == g.id).order_by(GroupMessage.id.desc()).limit(1))
        unread = db.scalar(select(func.count(GroupMessage.id)).where(GroupMessage.group_id == g.id, GroupMessage.id > cm.last_read_id,
                                                                     (GroupMessage.sender_id != user.id) | (GroupMessage.sender_id.is_(None)))) or 0
        out.append({"id": g.id, "name": g.name, "members": db.scalar(select(func.count(ChatGroupMember.id)).where(ChatGroupMember.group_id == g.id)),
                    "last": last.body if last else None, "at": last.created_at if last else g.created_at, "unread": unread, "role": cm.role})
    return sorted(out, key=lambda x: str(x["at"]), reverse=True)


@router.get("/{group_id}")
def group_detail(group_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g, m = _my_group(db, group_id, user)
    return {"id": g.id, "name": g.name, "role": m.role, "members": _members(db, g.id)}


@router.patch("/{group_id}")
def rename(group_id: int, data: RenameIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g, m = _my_group(db, group_id, user)
    if m.role != "admin":
        raise HTTPException(403, "Only a group admin can rename the group")
    g.name = data.name.strip()
    db.commit()
    return {"id": g.id, "name": g.name}


@router.get("/{group_id}/messages")
def group_messages(group_id: int, after: int = 0, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g, m = _my_group(db, group_id, user)
    rows = db.scalars(select(GroupMessage).where(GroupMessage.group_id == g.id, GroupMessage.id > after).order_by(GroupMessage.id).limit(200)).all()
    names = {}
    out = []
    for r in rows:
        if r.sender_id and r.sender_id not in names:
            u = db.get(User, r.sender_id)
            names[r.sender_id] = u.full_name if u else "Former member"
        out.append(_msg(r, names.get(r.sender_id)))
    if rows:
        m.last_read_id = max(m.last_read_id, rows[-1].id)
    db.query(Notification).filter(Notification.user_id == user.id, Notification.kind == "message", Notification.link == f"/messages?group={g.id}").update({"is_read": True})
    db.commit()
    return out


@router.post("/{group_id}/messages", status_code=201)
async def send_group_message(group_id: int, data: GroupMsgIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g, me = _my_group(db, group_id, user)
    m = GroupMessage(group_id=g.id, sender_id=user.id, body=data.body.strip())
    db.add(m)
    db.flush()
    me.last_read_id = m.id
    ids = list(db.scalars(select(ChatGroupMember.user_id).where(ChatGroupMember.group_id == g.id, ChatGroupMember.user_id != user.id)))
    for uid in ids:
        notify_message(db, uid, user, f"{user.full_name}: {m.body}", link=f"/messages?group={g.id}", label=f"New message in {g.name}")
    db.commit()
    payload = {"type": "group_message", **_msg(m, user.full_name)}
    await asyncio.gather(*(manager.send(uid, payload) for uid in [*ids, user.id]))
    return _msg(m, user.full_name)


@router.post("/{group_id}/members", status_code=201)
def add_members(group_id: int, data: AddMembersIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g, m = _my_group(db, group_id, user)
    if m.role != "admin":
        raise HTTPException(403, "Only a group admin can add people")
    have = db.scalar(select(func.count(ChatGroupMember.id)).where(ChatGroupMember.group_id == g.id)) or 0
    added = []
    for uid in dict.fromkeys(data.user_ids):
        u = db.get(User, uid)
        if _member(db, g.id, uid) is not None:
            continue
        if not u or u.role == Role.admin or not u.is_active or not _connected(db, user.id, uid):
            raise HTTPException(422, "You can only add people you are connected with")
        if have + len(added) >= MAX_MEMBERS:
            raise HTTPException(422, f"A group can have at most {MAX_MEMBERS} members")
        db.add(ChatGroupMember(group_id=g.id, user_id=uid))
        db.add(GroupMessage(group_id=g.id, sender_id=None, body=f"{user.full_name} added {u.full_name}"))
        added.append(uid)
    db.commit()
    return {"added": added, "members": _members(db, g.id)}


@router.delete("/{group_id}/members/{user_id}")
def remove_member(group_id: int, user_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Admins remove anyone; any member can leave. If the last admin leaves, the oldest member becomes admin."""
    g, me = _my_group(db, group_id, user)
    target = _member(db, g.id, user_id)
    if not target:
        raise HTTPException(404, "That person is not in the group")
    if user_id != user.id and me.role != "admin":
        raise HTTPException(403, "Only a group admin can remove people")
    name = db.get(User, user_id).full_name
    db.delete(target)
    db.flush()
    rest = db.scalars(select(ChatGroupMember).where(ChatGroupMember.group_id == g.id).order_by(ChatGroupMember.id)).all()
    if not rest:
        db.delete(g)
    else:
        if not any(r.role == "admin" for r in rest):
            rest[0].role = "admin"
        db.add(GroupMessage(group_id=g.id, sender_id=None, body=f"{name} left" if user_id == user.id else f"{user.full_name} removed {name}"))
    db.commit()
    return {"ok": True, "group_deleted": not rest}
