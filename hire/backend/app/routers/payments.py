"""Billing: catalog, checkout (Razorpay or the built-in TEST gateway), receipts, entitlements and admin pricing."""
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone

import requests
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal, get_db
from ..deps import get_current_user, require_admin
from ..models import Company, Course, CompanyMember, Entitlement, Order, Product, Role, User
from ..services import billing
from ..services.notifier import notify
from ..services.receipts import money, receipt_pdf

router = APIRouter(tags=["billing"])
settings = get_settings()

# Default catalogue, written to the DB by seed/ensure_catalog. The admin can change price, wording and availability afterwards.
DEFAULT_PRODUCTS = [
    dict(code="hiring_monthly", name="Hiring plan: monthly", audience="recruiter", interval="month", price_paise=499900, duration_days=30,
         description="Unlimited active jobs, talent search, exports and priority placement for your company.",
         features=["Unlimited active jobs", "Talent search with full results", "PDF / Excel reports", "Pro employer badge"]),
    dict(code="hiring_yearly", name="Hiring plan: yearly", audience="recruiter", interval="year", price_paise=4999900, duration_days=365,
         description="Everything in the monthly plan, billed once a year (2 months free).",
         features=["Everything in monthly", "2 months free", "Pro employer badge"]),
    dict(code="profile_boost", name="Profile boost (30 days)", audience="job_seeker", interval="month", price_paise=19900, duration_days=30,
         description="Appear first in recruiter talent search and people search, with a Featured tag.",
         features=["Listed first to recruiters", "Featured badge", "More profile visits"]),
    dict(code="profile_insights", name="Profile insights (30 days)", audience="job_seeker", interval="month", price_paise=14900, duration_days=30,
         description="See exactly which people and companies viewed your profile.",
         features=["Named list of profile viewers", "Companies that visited", "30-day view chart"]),
    dict(code="resume_pro", name="Remove resume watermark", audience="job_seeker", interval="once", price_paise=29900, duration_days=None,
         description="Every template is free to use. Pay once to download clean PDFs without the Hire Spark watermark, forever.",
         features=["Watermark-free PDFs", "Works with all 8 templates", "Unlimited downloads"]),
    dict(code="career_pro", name="Career guidance Pro", audience="job_seeker", interval="once", price_paise=49900, duration_days=None,
         description="Personalised career report: skill-gap analysis, 90-day plan, matching jobs and courses. Unlimited reports.",
         features=["AI skill-gap report", "90-day roadmap", "Unlimited reports", "Premium guidance videos"]),
]


def ensure_catalog(db: Session) -> None:
    have = set(db.scalars(select(Product.code)))
    for p in DEFAULT_PRODUCTS:
        if p["code"] not in have:
            db.add(Product(**p))
    db.flush()


def razorpay_enabled() -> bool:
    return bool(settings.razorpay_key_id and settings.razorpay_key_secret)


def gateway_name() -> str:
    return "razorpay" if razorpay_enabled() else "test"


# ---------------------------------------------------------------- resolving what is being bought
def _recruiter_company(db: Session, user: User) -> int | None:
    return db.scalar(select(CompanyMember.company_id).where(CompanyMember.user_id == user.id))


def resolve(db: Session, code: str, user: User) -> dict:
    if user.role == Role.admin:
        raise HTTPException(403, "Admin accounts cannot purchase")
    if code.startswith("course:"):
        try:
            c = db.get(Course, int(code.split(":", 1)[1]))
        except ValueError:
            c = None
        if not c or not c.is_published:
            raise HTTPException(404, "Course not found")
        if user.role != Role.job_seeker:
            raise HTTPException(403, "Courses are for job seekers")
        return dict(title=f"Course: {c.title}", amount=c.price_paise, days=None, company_id=None, code=code)
    p = db.scalar(select(Product).where(Product.code == code))
    if not p or not p.is_active:
        raise HTTPException(404, "Product not found")
    want = Role.recruiter if p.audience == "recruiter" else Role.job_seeker
    if user.role != want:
        raise HTTPException(403, f"This product is for {'recruiters' if p.audience == 'recruiter' else 'job seekers'}")
    company_id = None
    if p.audience == "recruiter":
        company_id = _recruiter_company(db, user)
        if not company_id:
            raise HTTPException(422, "Your account is not linked to a company")
    return dict(title=p.name, amount=p.price_paise, days=p.duration_days, company_id=company_id, code=p.code)


def fulfil(db: Session, order: Order, payment_id: str | None = None) -> Order:
    """Mark paid exactly once, grant what was bought, send the receipt."""
    if order.status == "paid":
        return order
    order.status, order.paid_at = "paid", datetime.now(timezone.utc)
    order.gateway_payment_id = payment_id or order.gateway_payment_id
    order.invoice_no = f"HS-{order.paid_at:%Y%m}-{order.id:06d}"
    if order.product_code.startswith("course:"):
        from .learning import enroll

        enroll(db, int(order.product_code.split(":", 1)[1]), order.user_id)
    else:
        p = db.scalar(select(Product).where(Product.code == order.product_code))
        billing.grant(db, order.product_code, days=p.duration_days if p else 30,
                      user_id=None if order.company_id else order.user_id, company_id=order.company_id, order_id=order.id)
    notify(db, order.user_id, "payment", "Congratulations on your purchase!",
           f"{order.title}: {money(order.amount_paise, order.currency)}. {congrats_for(order)['message']} Receipt {order.invoice_no}.", email=True, link="/billing")
    return order


# ---------------------------------------------------------------- checkout
class CheckoutIn(BaseModel):
    product_code: str = Field(min_length=3, max_length=60)


def congrats_for(o: Order) -> dict:
    code = o.product_code
    if code.startswith("course:"):
        msg = "You are enrolled! Open the course, watch every module video and submit each exercise for the admin to review."
    elif code == "resume_pro":
        msg = "Your resume downloads are now watermark-free. Pick any template and download your PDF."
    elif code == "career_pro":
        msg = "Career Pro is unlocked: unlimited career reports and all premium guidance videos are yours."
    elif code.startswith("hiring_"):
        msg = "Your company can now post unlimited jobs and use the full talent search."
    else:
        msg = "Your purchase is active. Thank you for choosing Hire Spark!"
    return {"title": "Congratulations!", "headline": f"You have successfully purchased {o.title}", "message": msg}


def _order_view(o: Order) -> dict:
    return {"congrats": congrats_for(o) if o.status == "paid" else None, "id": o.id, "title": o.title, "product_code": o.product_code, "amount_paise": o.amount_paise, "currency": o.currency, "status": o.status,
            "gateway": o.gateway, "invoice_no": o.invoice_no, "paid_at": o.paid_at, "created_at": o.created_at}


@router.get("/billing/catalog")
def catalog(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    aud = "recruiter" if user.role == Role.recruiter else "job_seeker"
    prods = db.scalars(select(Product).where(Product.audience == aud, Product.is_active.is_(True)).order_by(Product.price_paise)).all()
    cid = _recruiter_company(db, user) if user.role == Role.recruiter else None
    out = []
    for p in prods:
        owned = billing.active_entitlement(db, p.code, company_id=cid) if cid else billing.active_entitlement(db, p.code, user_id=user.id)
        out.append({"code": p.code, "name": p.name, "description": p.description, "interval": p.interval, "price_paise": p.price_paise, "features": p.features or [],
                    "owned": owned is not None, "expires_at": owned.expires_at if owned else None})
    return {"products": out, "gateway": gateway_name(), "test_mode": not razorpay_enabled(), "free_job_limit": settings.free_job_limit if cid else None}


@router.post("/billing/checkout", status_code=201)
def checkout(data: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = resolve(db, data.product_code, user)
    if item["code"].startswith("course:"):
        from .learning import is_enrolled

        if is_enrolled(db, int(item["code"].split(":")[1]), user.id):
            raise HTTPException(409, "You already own this course")
    order = Order(user_id=user.id, company_id=item["company_id"], product_code=item["code"], title=item["title"], amount_paise=item["amount"],
                  currency="INR", gateway=gateway_name())
    db.add(order)
    db.flush()
    if item["amount"] <= 0:  # free item: no gateway
        order.gateway = "free"
        fulfil(db, order)
        db.commit()
        return {**_order_view(order), "free": True}
    if razorpay_enabled():
        try:
            r = requests.post("https://api.razorpay.com/v1/orders", auth=(settings.razorpay_key_id, settings.razorpay_key_secret), timeout=15,
                              json={"amount": order.amount_paise, "currency": "INR", "receipt": f"hs-{order.id}", "notes": {"product": order.product_code, "user": str(user.id)}})
            r.raise_for_status()
            order.gateway_order_id = r.json()["id"]
        except Exception:
            db.rollback()
            raise HTTPException(502, "The payment gateway is unavailable. Please try again in a moment.") from None
    else:
        order.gateway_order_id = f"test_{secrets.token_hex(8)}"
    db.commit()
    return {**_order_view(order), "free": False, "gateway_order_id": order.gateway_order_id, "key_id": settings.razorpay_key_id if razorpay_enabled() else None,
            "test_mode": not razorpay_enabled(), "buyer": {"name": user.full_name, "email": user.email}}


def _own_order(db: Session, order_id: int, user: User) -> Order:
    o = db.get(Order, order_id)
    if not o or o.user_id != user.id:
        raise HTTPException(404, "Order not found")
    return o


class VerifyIn(BaseModel):
    razorpay_payment_id: str = Field(max_length=80)
    razorpay_signature: str = Field(max_length=200)


@router.post("/billing/orders/{order_id}/verify")
def verify(order_id: int, data: VerifyIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Razorpay Checkout success callback: the signature proves the payment, the browser's word is never trusted."""
    o = _own_order(db, order_id, user)
    if o.gateway != "razorpay" or not razorpay_enabled():
        raise HTTPException(409, "This order is not a Razorpay order")
    expected = hmac.new(settings.razorpay_key_secret.encode(), f"{o.gateway_order_id}|{data.razorpay_payment_id}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, data.razorpay_signature):
        o.status = "failed"
        db.commit()
        raise HTTPException(400, "Payment signature could not be verified")
    fulfil(db, o, data.razorpay_payment_id)
    db.commit()
    return _order_view(o)


class TestPayIn(BaseModel):
    success: bool = True


@router.post("/billing/orders/{order_id}/test-pay")
def test_pay(order_id: int, data: TestPayIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """TEST gateway only: simulates the card page so the whole flow can be tried without real money. Disabled once Razorpay keys are set."""
    if razorpay_enabled():
        raise HTTPException(403, "Test payments are disabled when a live gateway is configured")
    o = _own_order(db, order_id, user)
    if o.gateway != "test":
        raise HTTPException(409, "Not a test order")
    if o.status == "paid":
        return _order_view(o)
    if data.success:
        fulfil(db, o, f"test_pay_{secrets.token_hex(6)}")
    else:
        o.status = "failed"
    db.commit()
    return _order_view(o)


@router.post("/billing/webhook")
async def webhook(request: Request):
    """Razorpay server-to-server confirmation (covers the case where the browser closed before calling /verify)."""
    if not (razorpay_enabled() and settings.razorpay_webhook_secret):
        raise HTTPException(404, "Not configured")
    raw = await request.body()
    sig = request.headers.get("x-razorpay-signature", "")
    expected = hmac.new(settings.razorpay_webhook_secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise HTTPException(400, "Bad signature")
    event = json.loads(raw)
    if event.get("event") in ("payment.captured", "order.paid"):
        ent = event.get("payload", {}).get("payment", {}).get("entity", {})
        with SessionLocal() as db:
            o = db.scalar(select(Order).where(Order.gateway_order_id == ent.get("order_id")))
            if o and ent.get("amount") == o.amount_paise:
                fulfil(db, o, ent.get("id"))
                db.commit()
    return {"ok": True}


@router.get("/billing/orders")
def my_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [_order_view(o) for o in db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(100))]


@router.get("/billing/orders/{order_id}/receipt.pdf")
def receipt(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    o = db.get(Order, order_id)
    if not o or (o.user_id != user.id and user.role != Role.admin):
        raise HTTPException(404, "Order not found")
    if o.status != "paid":
        raise HTTPException(409, "Receipts are issued for paid orders")
    buyer = db.get(User, o.user_id)
    co = db.get(Company, o.company_id) if o.company_id else None
    pdf = receipt_pdf(invoice_no=o.invoice_no or str(o.id), issued=o.paid_at, buyer=buyer.full_name, email=buyer.email, company=co.name if co else None,
                      title=o.title, amount_paise=o.amount_paise, currency=o.currency, payment_id=o.gateway_payment_id, gateway=o.gateway,
                      seller=settings.invoice_company_name, gstin=settings.invoice_gstin, address=settings.invoice_address)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{o.invoice_no}.pdf"'})


@router.get("/billing/entitlements")
def my_entitlements(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cid = _recruiter_company(db, user) if user.role == Role.recruiter else None
    q = select(Entitlement).where((Entitlement.user_id == user.id) | (Entitlement.company_id == cid if cid else False))
    out = []
    for e in db.scalars(q.order_by(Entitlement.id.desc())):
        if billing.active_entitlement(db, e.product_code, user_id=e.user_id, company_id=e.company_id) is e:
            out.append({"code": e.product_code, "company": e.company_id is not None, "starts_at": e.starts_at, "expires_at": e.expires_at})
    jobs = None
    if cid:
        from ..models import Job

        used = db.scalar(select(func.count(Job.id)).where(Job.company_id == cid, Job.is_active.is_(True))) or 0
        has_plan = billing.company_has_plan(db, cid)
        jobs = {"active_jobs": used, "limit": None if has_plan else settings.free_job_limit, "has_plan": has_plan}
    return {"entitlements": out, "company_jobs": jobs}


# ---------------------------------------------------------------- admin
class ProductIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    description: str | None = Field(None, max_length=1000)
    price_paise: int = Field(ge=0, le=100_000_00)
    is_active: bool = True
    features: list[str] | None = Field(None, max_length=10)


@router.get("/admin/products")
def admin_products(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    out = [{"code": p.code, "name": p.name, "description": p.description, "audience": p.audience, "interval": p.interval, "price_paise": p.price_paise,
            "duration_days": p.duration_days, "is_active": p.is_active, "features": p.features or []} for p in db.scalars(select(Product).order_by(Product.audience, Product.price_paise))]
    return out


@router.put("/admin/products/{code}")
def admin_update_product(code: str, data: ProductIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    p = db.scalar(select(Product).where(Product.code == code))
    if not p:
        raise HTTPException(404, "Product not found")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    return {"code": p.code, "price_paise": p.price_paise, "is_active": p.is_active}


@router.get("/admin/orders")
def admin_orders(status: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    q = select(Order).order_by(Order.id.desc()).limit(200)
    if status:
        q = select(Order).where(Order.status == status).order_by(Order.id.desc()).limit(200)
    out = []
    for o in db.scalars(q):
        u = db.get(User, o.user_id)
        out.append({**_order_view(o), "buyer": u.full_name if u else None, "email": u.email if u else None})
    return out


@router.get("/admin/revenue")
def admin_revenue(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    paid = db.scalars(select(Order).where(Order.status == "paid")).all()
    by_product: dict[str, dict] = {}
    by_month: dict[str, int] = {}
    for o in paid:
        k = "course" if o.product_code.startswith("course:") else o.product_code
        d = by_product.setdefault(k, {"product": k, "orders": 0, "revenue_paise": 0})
        d["orders"] += 1
        d["revenue_paise"] += o.amount_paise
        m = f"{o.paid_at:%Y-%m}" if o.paid_at else "unknown"
        by_month[m] = by_month.get(m, 0) + o.amount_paise
    return {"total_paise": sum(o.amount_paise for o in paid), "orders": len(paid), "by_product": sorted(by_product.values(), key=lambda x: -x["revenue_paise"]),
            "by_month": [{"month": m, "revenue_paise": v} for m, v in sorted(by_month.items())], "gateway": gateway_name()}
