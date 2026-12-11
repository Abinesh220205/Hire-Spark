"""Entitlements: what a user or company has paid for."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import CompanyMember, Entitlement


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def active_entitlement(db: Session, code: str, *, user_id: int | None = None, company_id: int | None = None) -> Entitlement | None:
    q = select(Entitlement).where(Entitlement.product_code == code)
    if user_id is not None:
        q = q.where(Entitlement.user_id == user_id)
    if company_id is not None:
        q = q.where(Entitlement.company_id == company_id)
    now = _now()
    for e in db.scalars(q.order_by(Entitlement.id.desc())):
        exp = _aware(e.expires_at)
        if exp is None or exp > now:
            return e
    return None


def has(db: Session, code: str, *, user_id: int | None = None, company_id: int | None = None) -> bool:
    return active_entitlement(db, code, user_id=user_id, company_id=company_id) is not None


def company_ids_of(db: Session, user_id: int) -> list[int]:
    return list(db.scalars(select(CompanyMember.company_id).where(CompanyMember.user_id == user_id)))


def company_has_plan(db: Session, company_id: int) -> bool:
    """Any active recruiter hiring plan (monthly or yearly)."""
    return any(has(db, c, company_id=company_id) for c in ("hiring_monthly", "hiring_yearly"))


def grant(db: Session, code: str, *, days: int | None, user_id: int | None = None, company_id: int | None = None, order_id: int | None = None) -> Entitlement:
    """Create (or extend) an entitlement. days=None grants it for life."""
    cur = active_entitlement(db, code, user_id=user_id, company_id=company_id)
    now = _now()
    if cur is not None:
        if cur.expires_at is None or days is None:
            cur.expires_at = None if days is None or cur.expires_at is None else cur.expires_at
        else:
            cur.expires_at = max(_aware(cur.expires_at), now) + timedelta(days=days)
        cur.order_id = order_id or cur.order_id
        return cur
    e = Entitlement(user_id=user_id, company_id=company_id, product_code=code, order_id=order_id, starts_at=now,
                    expires_at=None if days is None else now + timedelta(days=days))
    db.add(e)
    db.flush()
    return e
