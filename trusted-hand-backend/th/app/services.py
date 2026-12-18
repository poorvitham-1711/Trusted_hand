"""Business logic. assess() is a rule-based placeholder: replace its body with a call to the Python AI/ML service."""
import calendar
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .security import hash_password

MONTHLY_RATE = 0.012  # 14.4% a year, same as the frontend


def emi(amount: float, months: int) -> float:
    r = MONTHLY_RATE
    return amount * r * (1 + r) ** months / ((1 + r) ** months - 1)


def max_eligible(income: float, obligations: float, months: int = 24) -> dict:
    room = max(0.0, 0.4 * income - obligations)
    return {"monthly_income": income, "existing_obligations": obligations, "emi_room": round(room),
            "max_amount": round(room * (1 - (1 + MONTHLY_RATE) ** -months) / MONTHLY_RATE), "tenure_months": months}


def clamp(x: float) -> int:
    return int(max(5, min(98, round(x))))


def assess(p: m.FinancialProfile) -> tuple[int, list[dict]]:
    inc = max(p.monthly_income, 1)
    dti = p.existing_obligations / inc
    savings = max(0.0, (inc - p.monthly_expenses - p.existing_obligations) / inc)
    vals = [("Repayment history", 85), ("Income stability", clamp(50 + p.employment_years * 8)),
            ("Credit utilisation", clamp(100 - dti * 150)), ("Existing debt", clamp(100 - dti * 250 + savings * 20))]
    return 300 + round(6 * sum(v for _, v in vals) / len(vals)), factors_out(vals)


def factors_out(vals) -> list[dict]:
    return [{"name": n, "value": v, "impact": "positive" if v >= 70 else "watch" if v >= 40 else "negative"} for n, v in vals]


def band(score: int) -> str:
    return "Low" if score >= 700 else "Medium" if score >= 640 else "High"


def add_months(d: date, n: int) -> date:
    y, mo = divmod(d.month - 1 + n, 12)
    return date(d.year + y, mo + 1, min(d.day, calendar.monthrange(d.year + y, mo + 1)[1]))


def notify(db: Session, user_id: int, message: str):
    db.add(m.Notification(user_id=user_id, message=message))


def get_onboarding(db: Session, user_id: int) -> m.Onboarding | None:
    return db.get(m.Onboarding, user_id)


def mask_pan(pan: str | None) -> str | None:
    return f"{pan[:2]}•••••{pan[-2:]}" if pan else None


def onboarding_out(ob: m.Onboarding | None, profile: bool = False) -> dict:
    if not ob:
        return {"step": 1, "done": False}
    return {"step": ob.step, "done": ob.done, "pan_status": "verified" if ob.pan_verified else "otp_sent" if ob.pan_otp else "not_verified",
            "pan_masked": mask_pan(ob.pan), "aadhaar_verified": ob.aadhaar_verified, "profile_saved": profile,
            "face_verified": ob.face_verified, "simulated": True}


def user_out(u: m.User) -> dict:
    return {"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role}


def app_out(a: m.Application) -> dict:
    return {"id": a.id, "code": f"TH-A{100 + a.id}", "purpose": a.purpose, "amount": a.amount, "tenure_months": a.tenure_months,
            "emi": round(a.emi), "status": a.status, "created_at": a.created_at}


def loan_code(l: m.Loan) -> str:
    return f"TH-L{40 + l.id}"


def create_loan(db: Session, user_id: int, principal: float, months: int, start: date, paid: int, app_id: int | None = None) -> m.Loan:
    e = emi(principal, months)
    loan = m.Loan(user_id=user_id, application_id=app_id, principal=principal, emi=e, tenure_months=months,
                  status="Closed" if paid >= months else "Active")
    db.add(loan)
    db.flush()
    for i in range(months):
        status = "Paid" if i < paid else "Upcoming" if i == paid else "Scheduled"
        inst = m.Installment(loan_id=loan.id, user_id=user_id, due_date=add_months(start, i), amount=e, status=status)
        db.add(inst)
        db.flush()
        if status == "Paid":
            db.add(m.Payment(user_id=user_id, loan_id=loan.id, installment_id=inst.id, paid_on=inst.due_date, amount=e, mode="UPI"))
    db.add(m.Agreement(user_id=user_id, loan_id=loan.id, status="Signed", signed_on=start))
    return loan


def seed_demo_lender(db: Session):
    if db.scalar(select(m.User).where(m.User.email == "arjun@example.com")):
        return
    db.add(m.User(full_name="Arjun Mehta", email="arjun@example.com", role="lender",
                  password_hash=hash_password("Demo@123")))
    db.commit()


def seed_demo(db: Session):
    """Creates the demo borrower and lender accounts used by the prototype."""
    if db.scalar(select(m.User).where(m.User.email == "priya@example.com")):
        seed_demo_lender(db)
        return
    u = m.User(full_name="Priya Sharma", email="priya@example.com", password_hash=hash_password("Demo@123"))
    db.add(u)
    db.flush()
    uid = u.id
    db.add_all([m.Onboarding(user_id=uid, step=6, pan="ABCDE1234F", pan_verified=True, aadhaar_verified=True, face_verified=True, done=True),
                m.Setting(user_id=uid),
                m.FinancialProfile(user_id=uid, profession="Salaried", detail_1="Acme Pvt Ltd", detail_2="Analyst", monthly_income=65000,
                                   income_source="Salary", employment_years=4, monthly_expenses=22000, existing_obligations=4000,
                                   loan_purpose="Business", requested_amount=200000, tenure_months=12),
                m.CreditAssessment(user_id=uid, score=742, factors=factors_out([("Repayment history", 92), ("Income stability", 78), ("Credit utilisation", 54), ("Existing debt", 31)]))])
    a1 = m.Application(user_id=uid, purpose="Education", amount=200000, tenure_months=12, emi=emi(200000, 12), status="Approved")
    a2 = m.Application(user_id=uid, purpose="Medical", amount=120000, tenure_months=12, emi=emi(120000, 12), status="Approved")
    a3 = m.Application(user_id=uid, purpose="Business", amount=200000, tenure_months=12, emi=emi(200000, 12), status="Under review")
    db.add_all([a1, a2, a3])
    db.flush()
    create_loan(db, uid, 200000, 12, date(2025, 6, 5), 12, a1.id)
    create_loan(db, uid, 120000, 12, date(2026, 7, 5), 6, a2.id)
    db.add_all([m.Document(user_id=uid, name="PAN card", status="Verified", updated_on=date(2026, 11, 12)),
                m.Document(user_id=uid, name="Aadhaar (simulated)", status="Verified", updated_on=date(2026, 11, 12)),
                m.Document(user_id=uid, name="Bank statement", status="In review", updated_on=date(2026, 12, 16)),
                m.Document(user_id=uid, name="Address proof", status="Missing")])
    for msg in ["EMI of the active loan is due on 05 Jan", "Bank statement is under review", "Application TH-A103 moved to review"]:
        notify(db, uid, msg)
    db.commit()
    seed_demo_lender(db)
