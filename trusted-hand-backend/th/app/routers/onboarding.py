import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models as m
from ..config import settings
from ..database import get_db
from ..deps import borrower
from ..schemas import FinancialProfileIn, PanSendIn, PanVerifyIn
from ..services import onboarding_out

router = APIRouter(prefix="/onboarding", tags=["onboarding"])
DEMO_OTP = "123456"


def state(db: Session, user: m.User) -> m.Onboarding:
    ob = db.get(m.Onboarding, user.id)
    if not ob:
        ob = m.Onboarding(user_id=user.id, step=2)
        db.add(ob)
        db.flush()
    return ob


def out(db, ob, **extra):
    return {**onboarding_out(ob, bool(db.get(m.FinancialProfile, ob.user_id))), **extra}


def need(ok: bool, msg: str):
    if not ok:
        raise HTTPException(409, msg)


@router.get("")
def get_state(user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    return out(db, state(db, user))


@router.post("/pan/send-otp")
def pan_send(body: PanSendIn, user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    ob = state(db, user)
    need(not ob.done, "Registration is already complete.")
    ob.pan, ob.pan_verified, ob.pan_attempts = body.pan, False, 0
    demo_pan = settings.demo_mode or settings.pan_demo_mode
    ob.pan_otp = DEMO_OTP if demo_pan else f"{secrets.randbelow(1_000_000):06d}"
    ob.step = 2
    db.commit()
    # Production: send ob.pan_otp through a licensed KYC provider. Never return it.
    return out(db, ob, message="OTP sent (simulated).",
               **({"demo_otp": DEMO_OTP} if demo_pan else {}))


@router.post("/pan/verify")
def pan_verify(body: PanVerifyIn, user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    ob = state(db, user)
    need(bool(ob.pan_otp), "Send a PAN OTP first.")
    if ob.pan_attempts >= 5:
        raise HTTPException(429, "Too many attempts. Request a new OTP.")
    if not secrets.compare_digest(body.otp, ob.pan_otp):
        ob.pan_attempts += 1
        db.commit()
        raise HTTPException(400, "Incorrect OTP. Check the code or resend it.")
    ob.pan_verified, ob.pan_otp, ob.step = True, None, max(ob.step, 3)
    db.commit()
    return out(db, ob, message="PAN verified (simulated).")


@router.post("/aadhaar/verify")
def aadhaar_verify(user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    """Simulated. Takes no Aadhaar number or OTP. No UIDAI call is made."""
    ob = state(db, user)
    need(ob.pan_verified, "Verify your PAN first.")
    ob.aadhaar_verified, ob.step = True, max(ob.step, 4)
    db.commit()
    return out(db, ob, message="Identity verified (simulated).")


@router.put("/financial-profile")
def save_profile(body: FinancialProfileIn, user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    ob = state(db, user)
    need(ob.aadhaar_verified, "Complete Aadhaar verification first.")
    db.merge(m.FinancialProfile(user_id=user.id, **body.model_dump()))
    ob.step = max(ob.step, 5)
    db.commit()
    return out(db, ob, message="Financial profile saved.")


@router.get("/financial-profile")
def get_profile(user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    p = db.get(m.FinancialProfile, user.id)
    if not p:
        raise HTTPException(404, "No financial profile saved yet.")
    return {c.name: getattr(p, c.name) for c in p.__table__.columns if c.name != "user_id"}


@router.post("/face/verify")
def face_verify(user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    """Simulated. No camera frames, images or biometric templates are received or stored."""
    ob = state(db, user)
    need(bool(db.get(m.FinancialProfile, user.id)), "Complete your financial profile first.")
    ob.face_verified, ob.step = True, 6
    db.commit()
    return out(db, ob, message="Face check passed (simulated).")


@router.post("/complete")
def complete(user: m.User = Depends(borrower), db: Session = Depends(get_db)):
    ob = state(db, user)
    need(ob.pan_verified and ob.aadhaar_verified and ob.face_verified and bool(db.get(m.FinancialProfile, user.id)),
         "Finish all verification steps first.")
    ob.done = True
    db.add(m.Notification(user_id=user.id, message="Welcome to Trusted Hand. Your account is ready."))
    db.commit()
    return out(db, ob, message="Your Trusted Hand account is ready!")
