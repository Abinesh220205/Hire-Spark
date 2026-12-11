import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (ChatGroup, ChatGroupMember, Comment, Connection, Follow, GroupMessage, Like, Message, Post, Role, SavedPost,
                      User, UserProfile)
from ..schemas import CommentIn, PostIn
from ..services.notifier import manager, notify

router = APIRouter(tags=["social"])
TAG_RE = re.compile(r"(?<![\w&])#([A-Za-z][A-Za-z0-9_]{1,29})")


def post_dict(db: Session, p: Post, me: User) -> dict:
    prof = db.scalar(select(UserProfile).where(UserProfile.user_id == p.author_id))
    original = db.get(Post, p.repost_of) if p.repost_of else None
    return {
        "id": p.id, "content": p.content, "image_url": p.image_url, "link_url": p.link_url, "video_url": p.video_url,
        "created_at": p.created_at, "url": f"/feed?post={p.id}",
        "saved": bool(db.scalar(select(SavedPost.id).where(SavedPost.post_id == p.id, SavedPost.user_id == me.id))),
        "author": {"id": p.author.id, "role": p.author.role, "full_name": p.author.full_name, "headline": prof.headline if prof else None, "avatar_url": prof.avatar_url if prof else None,
                   "following": bool(db.scalar(select(Follow.id).where(Follow.follower_id == me.id, Follow.followee_id == p.author_id)))},
        "tags": sorted({t.lower() for t in TAG_RE.findall(p.content)}),
        "likes": db.scalar(select(func.count(Like.id)).where(Like.post_id == p.id)) or 0,
        "liked": bool(db.scalar(select(Like.id).where(Like.post_id == p.id, Like.user_id == me.id))),
        "comments": db.scalar(select(func.count(Comment.id)).where(Comment.post_id == p.id)) or 0,
        "reposts": db.scalar(select(func.count(Post.id)).where(Post.repost_of == p.id)) or 0,
        "repost_of": post_dict(db, original, me) if original and original.repost_of is None else None,
    }


@router.get("/posts")
def feed(page: int = 1, tag: str | None = None, scope: str = "all", media: str | None = None, author_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """scope=all | following (people you follow or are connected to, plus yourself). tag filters by #hashtag. media=video|image shows only posts with that media."""
    q = select(Post).order_by(Post.created_at.desc(), Post.id.desc())
    if scope == "following":
        ids = {user.id, *db.scalars(select(Follow.followee_id).where(Follow.follower_id == user.id))}
        for c in db.scalars(select(Connection).where(Connection.status == "accepted", or_(Connection.requester_id == user.id, Connection.addressee_id == user.id))):
            ids.update({c.requester_id, c.addressee_id})
        q = q.where(Post.author_id.in_(ids))
    if media == "video":
        q = q.where(Post.video_url.is_not(None))
    elif media == "image":
        q = q.where(Post.image_url.is_not(None))
    if author_id:
        q = q.where(Post.author_id == author_id)
    if tag:
        q = q.where(func.lower(Post.content).like(f"%#{tag.lstrip('#').lower()}%"))
    posts = db.scalars(q.offset((page - 1) * 15).limit(15)).all()
    if tag:
        want = tag.lstrip("#").lower()
        posts = [p for p in posts if want in {t.lower() for t in TAG_RE.findall(p.content)}]
    return [post_dict(db, p, user) for p in posts]


@router.get("/trending")
def trending(days: int = 7, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Trending topics (hashtags) and discussions ranked by recent engagement."""
    since = datetime.now(timezone.utc) - timedelta(days=min(max(days, 1), 30))
    posts = db.scalars(select(Post).where(Post.created_at >= since, Post.repost_of.is_(None))).all()
    tags: Counter = Counter()
    scored = []
    for p in posts:
        for t in {t.lower() for t in TAG_RE.findall(p.content)}:
            tags[t] += 1
        likes = db.scalar(select(func.count(Like.id)).where(Like.post_id == p.id)) or 0
        comments = db.scalar(select(func.count(Comment.id)).where(Comment.post_id == p.id)) or 0
        reposts = db.scalar(select(func.count(Post.id)).where(Post.repost_of == p.id)) or 0
        scored.append((likes + 2 * comments + 2 * reposts, p))
    scored.sort(key=lambda x: (x[0], x[1].created_at), reverse=True)
    return {
        "topics": [{"tag": t, "posts": n} for t, n in tags.most_common(8)],
        "discussions": [{**post_dict(db, p, user), "score": sc} for sc, p in scored[:5] if sc > 0],
    }


@router.post("/posts", status_code=201)
def create_post(data: PostIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    for url in (data.image_url, data.link_url):
        if url and not url.lower().startswith(("http://", "https://", "/files/images/")):
            raise HTTPException(422, "Links must start with http:// or https://")
    if data.video_url and not re.fullmatch(r"/files/videos/[0-9a-f]{32}\.(mp4|webm)", data.video_url):
        raise HTTPException(422, "Upload the video first, then post it")
    p = Post(author_id=user.id, **data.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return post_dict(db, p, user)


@router.delete("/posts/{post_id}", status_code=204)
def delete_post(post_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    if p.author_id != user.id and user.role != Role.admin:
        raise HTTPException(403, "Not your post")
    db.delete(p)
    db.commit()


@router.post("/posts/{post_id}/like")
def like(post_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    ex = db.scalar(select(Like).where(Like.post_id == post_id, Like.user_id == user.id))
    if ex:
        db.delete(ex)
        liked = False
    else:
        db.add(Like(post_id=post_id, user_id=user.id))
        liked = True
        if p.author_id != user.id:
            notify(db, p.author_id, "like", "New like", f"{user.full_name} liked your post.", link=f"/feed?post={post_id}")
    db.commit()
    return {"liked": liked, "likes": db.scalar(select(func.count(Like.id)).where(Like.post_id == post_id))}


@router.post("/posts/{post_id}/repost", status_code=201)
def repost(post_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    root = p.repost_of or p.id
    r = Post(author_id=user.id, content="", repost_of=root)
    db.add(r)
    db.commit()
    db.refresh(r)
    return post_dict(db, r, user)


@router.get("/posts/{post_id}/comments")
def comments(post_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(Comment).where(Comment.post_id == post_id).order_by(Comment.created_at)).all()
    return [{"id": c.id, "content": c.content, "created_at": c.created_at,
             "author": {"id": c.author.id, "full_name": c.author.full_name}} for c in rows]


@router.post("/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: int, data: CommentIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    c = Comment(post_id=post_id, author_id=user.id, content=data.content)
    db.add(c)
    if p.author_id != user.id:
        notify(db, p.author_id, "comment", "New comment", f"{user.full_name} commented on your post.", link=f"/feed?post={post_id}")
    db.commit()
    db.refresh(c)
    return {"id": c.id, "content": c.content, "created_at": c.created_at, "author": {"id": user.id, "full_name": user.full_name}}


# ---------------- connections ----------------
def _conn_between(db: Session, a: int, b: int) -> Connection | None:
    return db.scalar(select(Connection).where(
        or_((Connection.requester_id == a) & (Connection.addressee_id == b),
            (Connection.requester_id == b) & (Connection.addressee_id == a))))


@router.post("/connections/{user_id}", status_code=201)
def request_connection(user_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user_id == user.id:
        raise HTTPException(422, "You cannot connect with yourself")
    target = db.get(User, user_id)
    if not target or target.role == Role.admin:
        raise HTTPException(404, "User not found")
    if _conn_between(db, user.id, user_id):
        raise HTTPException(409, "Connection already exists or is pending")
    db.add(Connection(requester_id=user.id, addressee_id=user_id))
    notify(db, user_id, "connection", "Connection request", f"{user.full_name} wants to connect.", link="/network?tab=requests")
    db.commit()
    return {"status": "pending"}


@router.patch("/connections/{user_id}")
def respond(user_id: int, accept: bool = True, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.scalar(select(Connection).where(Connection.requester_id == user_id, Connection.addressee_id == user.id, Connection.status == "pending"))
    if not c:
        raise HTTPException(404, "No pending request")
    c.status = "accepted" if accept else "declined"
    if accept:
        notify(db, user_id, "connection", "Connection accepted", f"{user.full_name} accepted your request.", link=f"/profile/{user.id}")
    db.commit()
    return {"status": c.status}


@router.get("/connections")
def my_connections(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Connection).where(or_(Connection.requester_id == user.id, Connection.addressee_id == user.id))).all()
    out = []
    for c in rows:
        other_id = c.addressee_id if c.requester_id == user.id else c.requester_id
        o = db.get(User, other_id)
        prof = db.scalar(select(UserProfile).where(UserProfile.user_id == other_id))
        out.append({"user_id": other_id, "full_name": o.full_name, "headline": prof.headline if prof else None,
                    "status": c.status, "incoming": c.addressee_id == user.id})
    return out


@router.get("/connections/suggestions")
def suggestions(db: Session = Depends(get_db), user: User = Depends(get_current_user), limit: int = 5):
    taken = {user.id}
    for c in db.scalars(select(Connection).where(or_(Connection.requester_id == user.id, Connection.addressee_id == user.id))):
        taken.update({c.requester_id, c.addressee_id})
    users = db.scalars(select(User).where(User.id.notin_(taken), User.role != Role.admin, User.is_active.is_(True)).limit(limit)).all()
    out = []
    for u in users:
        prof = db.scalar(select(UserProfile).where(UserProfile.user_id == u.id))
        out.append({"user_id": u.id, "full_name": u.full_name, "headline": prof.headline if prof else None, "avatar_url": prof.avatar_url if prof else None,
                    "following": bool(db.scalar(select(Follow.id).where(Follow.follower_id == user.id, Follow.followee_id == u.id)))})
    return out


@router.get("/search/people")
def search_people(q: str, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    users = db.scalars(select(User).where(func.lower(User.full_name).like(f"%{q.lower()}%"), User.role != Role.admin, User.is_active.is_(True)).limit(20)).all()
    out = []
    for u in users:
        prof = db.scalar(select(UserProfile).where(UserProfile.user_id == u.id))
        out.append({"user_id": u.id, "full_name": u.full_name, "headline": prof.headline if prof else None,
                    "avatar_url": prof.avatar_url if prof else None,
                    "following": bool(db.scalar(select(Follow.id).where(Follow.follower_id == me.id, Follow.followee_id == u.id)))})
    return out



# ---------------- one-way follow ----------------
@router.post("/follow/{user_id}", status_code=201)
def follow(user_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user_id == user.id:
        raise HTTPException(422, "You cannot follow yourself")
    target = db.get(User, user_id)
    if not target or target.role == Role.admin or not target.is_active:
        raise HTTPException(404, "User not found")
    if db.scalar(select(Follow.id).where(Follow.follower_id == user.id, Follow.followee_id == user_id)):
        return {"following": True}
    db.add(Follow(follower_id=user.id, followee_id=user_id))
    notify(db, user_id, "follow", "New follower", f"{user.full_name} started following you.", link=f"/profile/{user.id}")
    db.commit()
    return {"following": True}


@router.delete("/follow/{user_id}")
def unfollow(user_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    f = db.scalar(select(Follow).where(Follow.follower_id == user.id, Follow.followee_id == user_id))
    if f:
        db.delete(f)
        db.commit()
    return {"following": False}


@router.get("/follow")
def follow_lists(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    def people(ids):
        out = []
        for uid in ids:
            u = db.get(User, uid)
            prof = db.scalar(select(UserProfile).where(UserProfile.user_id == uid))
            if u:
                out.append({"user_id": uid, "full_name": u.full_name, "headline": prof.headline if prof else None,
                            "avatar_url": prof.avatar_url if prof else None})
        return out
    following = list(db.scalars(select(Follow.followee_id).where(Follow.follower_id == user.id)))
    followers = list(db.scalars(select(Follow.follower_id).where(Follow.followee_id == user.id)))
    return {"following": people(following), "followers": people(followers)}


# ---------------- save + share ----------------
@router.get("/posts/saved/me")
def saved_posts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Post).join(SavedPost, SavedPost.post_id == Post.id).where(SavedPost.user_id == user.id).order_by(SavedPost.id.desc())).all()
    return [post_dict(db, p, user) for p in rows]


@router.get("/posts/{post_id}")
def get_post(post_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    return post_dict(db, p, user)


@router.post("/posts/{post_id}/save")
def toggle_save(post_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.get(Post, post_id):
        raise HTTPException(404, "Post not found")
    ex = db.scalar(select(SavedPost).where(SavedPost.post_id == post_id, SavedPost.user_id == user.id))
    if ex:
        db.delete(ex)
    else:
        db.add(SavedPost(post_id=post_id, user_id=user.id))
    db.commit()
    return {"saved": ex is None}


class ShareIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=20)
    group_ids: list[int] = Field(default_factory=list, max_length=10)
    note: str | None = Field(None, max_length=500)


@router.post("/posts/{post_id}/share")
async def share_post(post_id: int, data: ShareIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Send a post to connections (private message) and/or your groups. Returns the link for copy/paste sharing too."""
    from .groups import _member
    from .messaging import can_message, msg_dict, notify_message

    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "Post not found")
    text = (f"{data.note.strip()}\n" if data.note and data.note.strip() else "") + f"Shared a post: /feed?post={p.id}"
    sent_dm, sent_groups, skipped = [], [], []
    pushes = []
    for uid in dict.fromkeys(data.user_ids):
        other = db.get(User, uid)
        if not other or not can_message(db, user, other):
            skipped.append(uid)
            continue
        m = Message(sender_id=user.id, recipient_id=uid, body=text)
        db.add(m)
        db.flush()
        notify_message(db, uid, user, text)
        sent_dm.append(uid)
        pushes.append((uid, {"type": "message", **msg_dict(m), "sender_name": user.full_name}))
    for gid in dict.fromkeys(data.group_ids):
        if not _member(db, gid, user.id):
            skipped.append(f"group:{gid}")
            continue
        g = db.get(ChatGroup, gid)
        gm = GroupMessage(group_id=gid, sender_id=user.id, body=text)
        db.add(gm)
        db.flush()
        for mem in db.scalars(select(ChatGroupMember.user_id).where(ChatGroupMember.group_id == gid, ChatGroupMember.user_id != user.id)):
            notify_message(db, mem, user, f"{user.full_name}: {text}", link=f"/messages?group={gid}", label=f"New message in {g.name}")
            pushes.append((mem, {"type": "group_message", "id": gm.id, "group_id": gid, "sender_id": user.id, "sender_name": user.full_name, "body": text, "created_at": str(gm.created_at)}))
        sent_groups.append(gid)
    db.commit()
    for uid, payload in pushes:
        await manager.send(uid, payload)
    return {"url": f"/feed?post={p.id}", "sent_to_users": sent_dm, "sent_to_groups": sent_groups, "skipped": skipped}
