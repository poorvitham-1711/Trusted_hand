import os
import re
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from ..config import settings
from ..database import get_db
from ..deps import onboarded
from ..schemas import ApplicationIn, PayIn, ProfilePatch, SettingsIn
from ..services import app_out, assess, band, emi, factors_out, loan_code, mask_pan, max_eligible, notify, user_out, add_months

router = APIRouter(prefix="/borrower", tags=["borrower"], dependencies=[Depends(onboarded)])
tools = APIRouter(prefix="/tools", tags=["tools"])
ME = Depends(onboarded)


def score_out(db: Session, uid: int):
    a = db.get(m.CreditAssessment, uid)
    return None if not a else {"score": a.score, "max": 900, "risk_band": band(a.score), "factors": a.factors, "assessed_at": a.created_at}


def verification(db: Session, uid: int) -> list[dict]:
    ob = db.get(m.Onboarding, uid)
    s = lambda ok: "Verified" if ok else "Pending"
    return [{"name": "PAN", "status": s(ob.pan_verified)}, {"name": "Aadhaar (simulated)", "status": s(ob.aadhaar_verified)},
            {"name": "Financial profile", "status": s(bool(db.get(m.FinancialProfile, uid)))}, {"name": "Face check (simulated)", "status": s(ob.face_verified)}]


@router.get("/dashboard")
def dashboard(user: m.User = ME, db: Session = Depends(get_db)):
    uid = user.id
    loans = db.scalars(select(m.Loan).where(m.Loan.user_id == uid)).all()
    active = [l for l in loans if l.status == "Active"]
    unpaid = db.scalars(select(m.Installment).where(m.Installment.user_id == uid, m.Installment.status != "Paid").order_by(m.Installment.due_date)).all()
    nxt = next((i for i in unpaid if i.status == "Upcoming"), None)
    today = date.today()
    months = [add_months(date(today.year, today.month, 1), -k) for k in range(5, -1, -1)]
    paid = db.scalars(select(m.Payment).where(m.Payment.user_id == uid)).all()
    totals = [round(sum(p.amount for p in paid if (p.paid_on.year, p.paid_on.month) == (d.year, d.month))) for d in months]
    apps = db.scalars(select(m.Application).where(m.Application.user_id == uid).order_by(m.Application.id.desc()).limit(3)).all()
    notes = db.scalars(select(m.Notification).where(m.Notification.user_id == uid).order_by(m.Notification.id.desc()).limit(5)).all()
    sc = score_out(db, uid)
    return {"greeting_name": user.full_name.split()[0],
            "kpis": {"total_borrowed": round(sum(l.principal for l in loans)), "active_loans": len(active),
                     "outstanding": round(sum(i.amount for i in unpaid)),
                     "next_emi": {"amount": round(nxt.amount), "due_date": nxt.due_date} if nxt else None},
            "credit_score": sc, "risk_factors": sc["factors"] if sc else [],
            "recent_applications": [app_out(a) for a in apps],
            "repayment_overview": {"labels": [d.strftime("%b") for d in months], "values": totals},
            "recent_activity": [{"message": n.message, "created_at": n.created_at} for n in notes],
            "verification": verification(db, uid)}


@router.get("/applications")
def applications(user: m.User = ME, db: Session = Depends(get_db)):
    return [app_out(a) for a in db.scalars(select(m.Application).where(m.Application.user_id == user.id).order_by(m.Application.id.desc()))]


@router.post("/applications", status_code=201)
def apply(body: ApplicationIn, user: m.User = ME, db: Session = Depends(get_db)):
    a = m.Application(user_id=user.id, purpose=body.purpose, amount=body.amount, tenure_months=body.tenure_months,
                      emi=emi(body.amount, body.tenure_months))
    db.add(a)
    profile = db.get(m.FinancialProfile, user.id)
    if profile:  # AI credit assessment runs on first application, then refreshes
        score, factors = assess(profile)
        db.merge(m.CreditAssessment(user_id=user.id, score=score, factors=factors))
    db.flush()
    notify(db, user.id, f"Application TH-A{100 + a.id} submitted and moved to review")
    db.commit()
    return {**app_out(a), "credit_score": score_out(db, user.id)}


@router.get("/loans")
def loans(user: m.User = ME, db: Session = Depends(get_db)):
    out = []
    for l in db.scalars(select(m.Loan).where(m.Loan.user_id == user.id).order_by(m.Loan.id.desc())):
        nxt = db.scalar(select(m.Installment).where(m.Installment.loan_id == l.id, m.Installment.status == "Upcoming"))
        out.append({"id": l.id, "code": loan_code(l), "principal": round(l.principal), "emi": round(l.emi), "tenure_months": l.tenure_months,
                    "next_due": nxt.due_date if nxt else None, "status": l.status})
    return out


@router.get("/repayments")
def repayments(user: m.User = ME, db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Installment).join(m.Loan, m.Loan.id == m.Installment.loan_id)
                      .where(m.Installment.user_id == user.id, m.Loan.status == "Active").order_by(m.Installment.due_date)).all()
    return [{"id": i.id, "loan_code": loan_code(db.get(m.Loan, i.loan_id)), "due_date": i.due_date, "amount": round(i.amount), "status": i.status} for i in rows]


@router.post("/repayments/{installment_id}/pay")
def pay(installment_id: int, body: PayIn, user: m.User = ME, db: Session = Depends(get_db)):
    i = db.get(m.Installment, installment_id)
    if not i or i.user_id != user.id:
        raise HTTPException(404, "Installment not found.")
    if i.status != "Upcoming":
        raise HTTPException(409, "Only the next due EMI can be paid." if i.status == "Scheduled" else "This EMI is already paid.")
    i.status = "Paid"
    db.add(m.Payment(user_id=user.id, loan_id=i.loan_id, installment_id=i.id, paid_on=date.today(), amount=i.amount, mode=body.mode))
    nxt = db.scalar(select(m.Installment).where(m.Installment.loan_id == i.loan_id, m.Installment.status == "Scheduled").order_by(m.Installment.due_date))
    if nxt:
        nxt.status = "Upcoming"
    else:
        db.get(m.Loan, i.loan_id).status = "Closed"
    notify(db, user.id, f"Payment of ₹{round(i.amount):,} received")
    db.commit()
    return {"message": "Payment received (simulated).", "installment_id": i.id, "status": "Paid"}


@router.get("/payments")
def payments(user: m.User = ME, db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Payment).where(m.Payment.user_id == user.id).order_by(m.Payment.paid_on.desc(), m.Payment.id.desc())).all()
    return [{"id": p.id, "date": p.paid_on, "loan_code": loan_code(db.get(m.Loan, p.loan_id)), "amount": round(p.amount), "mode": p.mode, "status": p.status} for p in rows]


@router.get("/documents")
def documents(user: m.User = ME, db: Session = Depends(get_db)):
    return [{"id": d.id, "name": d.name, "status": d.status, "updated_on": d.updated_on} for d in db.scalars(select(m.Document).where(m.Document.user_id == user.id).order_by(m.Document.id))]


@router.post("/documents", status_code=201)
async def upload(name: str = Form(min_length=2, max_length=60), file: UploadFile = File(...), user: m.User = ME, db: Session = Depends(get_db)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in {".pdf", ".png", ".jpg", ".jpeg"}:
        raise HTTPException(422, "Upload a PDF, PNG or JPG file.")
    data = await file.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "File is larger than 5 MB.")
    folder = os.path.join(settings.upload_dir, str(user.id))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{uuid.uuid4().hex}{ext}")  # server-generated name, never the client's
    with open(path, "wb") as f:
        f.write(data)
    d = db.scalar(select(m.Document).where(m.Document.user_id == user.id, func.lower(m.Document.name) == name.strip().lower()))
    d = d or m.Document(user_id=user.id, name=name.strip())
    d.status, d.updated_on, d.file_path = "In review", date.today(), path  # file_path becomes an IPFS CID later
    db.add(d)
    notify(db, user.id, f"{d.name} uploaded and under review")
    db.commit()
    return {"id": d.id, "name": d.name, "status": d.status, "updated_on": d.updated_on}


@router.get("/verification")
def verification_status(user: m.User = ME, db: Session = Depends(get_db)):
    return verification(db, user.id)


@router.get("/agreements")
def agreements(user: m.User = ME, db: Session = Depends(get_db)):
    return [{"id": a.id, "loan_code": loan_code(db.get(m.Loan, a.loan_id)), "status": a.status, "signed_on": a.signed_on}
            for a in db.scalars(select(m.Agreement).where(m.Agreement.user_id == user.id).order_by(m.Agreement.id.desc()))]


@router.get("/notifications")
def notifications(user: m.User = ME, db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Notification).where(m.Notification.user_id == user.id).order_by(m.Notification.id.desc()).limit(50)).all()
    return {"unread": sum(1 for n in rows if not n.read), "items": [{"id": n.id, "message": n.message, "created_at": n.created_at, "read": n.read} for n in rows]}


@router.post("/notifications/read-all", status_code=204)
def read_all(user: m.User = ME, db: Session = Depends(get_db)):
    for n in db.scalars(select(m.Notification).where(m.Notification.user_id == user.id, m.Notification.read == False)):  # noqa: E712
        n.read = True
    db.commit()


@router.get("/credit-score")
def credit_score(user: m.User = ME, db: Session = Depends(get_db)):
    return score_out(db, user.id) or {"score": None, "message": "Apply for a loan to get your AI credit score."}


@router.get("/risk-assessment")
def risk(user: m.User = ME, db: Session = Depends(get_db)):
    sc = score_out(db, user.id)
    return {"factors": sc["factors"], "risk_band": sc["risk_band"]} if sc else {"factors": [], "risk_band": None}


@router.get("/financial-profile")
def fin_profile(user: m.User = ME, db: Session = Depends(get_db)):
    p = db.get(m.FinancialProfile, user.id)
    return {c.name: getattr(p, c.name) for c in p.__table__.columns if c.name != "user_id"}


@router.get("/eligibility")
def eligibility(user: m.User = ME, db: Session = Depends(get_db)):
    p = db.get(m.FinancialProfile, user.id)
    return max_eligible(p.monthly_income, p.existing_obligations)


@router.get("/profile")
def profile(user: m.User = ME, db: Session = Depends(get_db)):
    return {**user_out(user), "pan_masked": mask_pan(db.get(m.Onboarding, user.id).pan)}


@router.patch("/profile")
def patch_profile(body: ProfilePatch, user: m.User = ME, db: Session = Depends(get_db)):
    user.full_name = " ".join(body.full_name.split())
    db.add(user)
    db.commit()
    return user_out(user)


@router.get("/settings")
def get_settings(user: m.User = ME, db: Session = Depends(get_db)):
    s = db.get(m.Setting, user.id) or m.Setting(user_id=user.id)
    return {"email_notifications": s.email_notifications, "emi_reminders": s.emi_reminders, "two_factor": s.two_factor}


@router.put("/settings")
def put_settings(body: SettingsIn, user: m.User = ME, db: Session = Depends(get_db)):
    db.merge(m.Setting(user_id=user.id, **body.model_dump()))
    db.commit()
    return body


@tools.get("/emi")
def emi_calc(amount: float, months: int):
    if not (1_000 <= amount <= 10_000_000) or not (1 <= months <= 120):
        raise HTTPException(422, "Amount must be ₹1,000 to ₹1,00,00,000 and tenure 1 to 120 months.")
    e = emi(amount, months)
    return {"emi": round(e), "total_interest": round(e * months - amount), "total_payable": round(e * months), "annual_rate_percent": 14.4}
