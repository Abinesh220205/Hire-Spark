"""Network page: search, connections, requests, followers/following, followed companies."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Company, CompanyFollow, CompanyMember, Connection, Entitlement, Follow, Role, User, UserProfile
from ..services import billing, prefs
from ..services.company import company_card

router = APIRouter(tags=["network"])


def conn_status(db: Session, me_id: int, other_id: int) -> str:
    c = db.scalar(select(Connection).where(or_((Connection.requester_id == me_id) & (Connection.addressee_id == other_id),
                                               (Connection.requester_id == other_id) & (Connection.addressee_id == me_id))))
    if not c or c.status == "declined":
        return "none"
    if c.status == "accepted":
        return "connected"
    return "pending_out" if c.requester_id == me_id else "pending_in"


def boosted_ids(db: Session) -> set[int]:
    now = func.now()
    rows = db.scalars(select(Entitlement).where(Entitlement.product_code == "profile_boost", Entitlement.user_id.is_not(None)))
    return {e.user_id for e in rows if billing.active_entitlement(db, "profile_boost", user_id=e.user_id)}


def person_card(db: Session, me_id: int, u: User, boosted: set[int] | None = None) -> dict:
    p = db.scalar(select(UserProfile).where(UserProfile.user_id == u.id))
    company = None
    if u.role == Role.recruiter:
        cid = db.scalar(select(CompanyMember.company_id).where(CompanyMember.user_id == u.id))
        c = db.get(Company, cid) if cid else None
        company = {"id": c.id, "name": c.name, "is_verified": c.is_verified} if c else None
    return {
        "user_id": u.id, "full_name": u.full_name, "role": u.role, "headline": p.headline if p else None,
        "avatar_url": p.avatar_url if p else None, "location": p.location if p else None, "open_to_work": bool(p and p.open_to_work),
        "company": company, "connection_status": conn_status(db, me_id, u.id) if u.id != me_id else "self",
        "following": bool(db.scalar(select(Follow.id).where(Follow.follower_id == me_id, Follow.followee_id == u.id))),
        "featured": bool(boosted and u.id in boosted),
    }


def _visible(u: User | None) -> bool:
    return bool(u and u.is_active and u.role != Role.admin)


def _cards(db: Session, me: User, ids: list[int], boosted: set[int]) -> list[dict]:
    out = []
    for uid in ids:
        u = db.get(User, uid)
        if _visible(u):
            out.append(person_card(db, me.id, u, boosted))
    return out


@router.get("/network")
def network(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    boosted = boosted_ids(db)
    rows = db.scalars(select(Connection).where(or_(Connection.requester_id == me.id, Connection.addressee_id == me.id))).all()
    connected = [c.addressee_id if c.requester_id == me.id else c.requester_id for c in rows if c.status == "accepted"]
    incoming = [c.requester_id for c in rows if c.status == "pending" and c.addressee_id == me.id]
    outgoing = [c.addressee_id for c in rows if c.status == "pending" and c.requester_id == me.id]
    followers = list(db.scalars(select(Follow.follower_id).where(Follow.followee_id == me.id).order_by(Follow.id.desc())))
    following = list(db.scalars(select(Follow.followee_id).where(Follow.follower_id == me.id).order_by(Follow.id.desc())))
    cos = [db.get(Company, cid) for cid in db.scalars(select(CompanyFollow.company_id).where(CompanyFollow.user_id == me.id))]
    return {
        "counts": {"connections": len(connected), "requests": len(incoming), "sent": len(outgoing), "followers": len(followers),
                   "following": len(following), "companies": len(cos)},
        "connections": _cards(db, me, connected, boosted), "requests": _cards(db, me, incoming, boosted), "sent": _cards(db, me, outgoing, boosted),
        "followers": _cards(db, me, followers, boosted), "following": _cards(db, me, following, boosted),
        "companies": [company_card(db, c, me.id) for c in cos if c],
    }


@router.get("/search")
def search(q: str = "", type: str = "all", limit: int = 20, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    """People (name, headline, skills) and companies (name, industry). Featured (paid reach) profiles are listed first."""
    q = q.strip().lower()
    limit = max(1, min(limit, 40))
    people, companies = [], []
    if type in ("all", "people") and q:
        like = f"%{q}%"
        from ..models import Skill, UserSkill

        by_skill = select(UserSkill.user_id).join(Skill, Skill.id == UserSkill.skill_id).where(func.lower(Skill.name).like(like))
        users = db.scalars(select(User).outerjoin(UserProfile, UserProfile.user_id == User.id).where(
            User.role != Role.admin, User.is_active.is_(True), User.id != me.id,
            or_(func.lower(User.full_name).like(like), func.lower(UserProfile.headline).like(like), User.id.in_(by_skill))).limit(limit * 3)).all()
        boosted = boosted_ids(db)
        users = [u for u in users if prefs.merged(u.settings)["privacy"]["show_in_search"]]
        users.sort(key=lambda u: (u.id not in boosted, u.full_name.lower()))
        people = [person_card(db, me.id, u, boosted) for u in users[:limit]]
    if type in ("all", "companies") and q:
        cs = db.scalars(select(Company).where(or_(func.lower(Company.name).like(f"%{q}%"), func.lower(Company.industry).like(f"%{q}%"))).order_by(Company.name).limit(limit)).all()
        companies = [company_card(db, c, me.id) for c in cs]
    return {"people": people, "companies": companies}


def _lists(db: Session, me: User, user_id: int, kind: str) -> list[dict]:
    u = db.get(User, user_id)
    if not _visible(u):
        raise HTTPException(404, "User not found")
    if user_id != me.id and not prefs.merged(u.settings)["privacy"]["show_followers"] and me.role != Role.admin:
        raise HTTPException(403, "This person keeps their network private")
    if kind == "followers":
        ids = list(db.scalars(select(Follow.follower_id).where(Follow.followee_id == user_id)))
    elif kind == "following":
        ids = list(db.scalars(select(Follow.followee_id).where(Follow.follower_id == user_id)))
    else:
        rows = db.scalars(select(Connection).where(Connection.status == "accepted", or_(Connection.requester_id == user_id, Connection.addressee_id == user_id)))
        ids = [c.addressee_id if c.requester_id == user_id else c.requester_id for c in rows]
    return _cards(db, me, ids, boosted_ids(db))


@router.get("/users/{user_id}/followers")
def followers_of(user_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    return _lists(db, me, user_id, "followers")


@router.get("/users/{user_id}/following")
def following_of(user_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    return _lists(db, me, user_id, "following")


@router.get("/users/{user_id}/connections")
def connections_of(user_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    return _lists(db, me, user_id, "connections")


@router.delete("/connections/{user_id}")
def remove_connection(user_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    """Remove a connection, withdraw a request you sent, or ignore one you received."""
    c = db.scalar(select(Connection).where(or_((Connection.requester_id == me.id) & (Connection.addressee_id == user_id),
                                               (Connection.requester_id == user_id) & (Connection.addressee_id == me.id))))
    if not c:
        raise HTTPException(404, "No connection with this person")
    db.delete(c)
    db.commit()
    return {"connection_status": "none"}


@router.get("/companies/following")
def companies_following(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    cs = [db.get(Company, cid) for cid in db.scalars(select(CompanyFollow.company_id).where(CompanyFollow.user_id == me.id))]
    return [company_card(db, c, me.id) for c in cs if c]
