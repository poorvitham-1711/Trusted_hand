import hashlib
import secrets
import smtplib
import time

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models as m
from ..config import settings
from ..database import get_db
from ..deps import bearer, current_user
from ..email_service import send_verification_code
from ..schemas import EmailIn, EmailVerifyIn, ForgotIn, LoginIn, RegisterIn
from ..security import DUMMY_HASH, create_access_token, decode_token, hash_password, verify_password
from ..services import get_onboarding, onboarding_out, user_out

router = APIRouter(prefix="/auth", tags=["auth"])
EMAIL_OTP = "123456"
EMAIL_OTP_TTL = 600
EMAIL_OTP_MAX_ATTEMPTS = 5


def new_email_code() -> str:
    return EMAIL_OTP if settings.demo_mode else f"{secrets.randbelow(1_000_000):06d}"


def code_hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def dispatch_email_code(email: str, code: str) -> None:
    try:
        send_verification_code(email, code)
    except (OSError, RuntimeError, smtplib.SMTPException) as exc:
        raise HTTPException(503, "Verification email could not be sent. Check the email server settings and try again.") from exc


def account_onboarding(db: Session, user: m.User) -> dict:
    if user.role in {"lender", "admin"}:
        return {"step": 0, "done": True}
    ob = get_onboarding(db, user.id)
    return onboarding_out(ob, bool(db.get(m.FinancialProfile, user.id)))


def session_out(db: Session, user: m.User) -> dict:
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "user": user_out(user),
            "onboarding": account_onboarding(db, user)}


@router.post("/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(m.User).where(m.User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    user = m.User(full_name=body.full_name, email=email, password_hash=hash_password(body.password))
    code = new_email_code()
    try:
        db.add(user)
        db.flush()
        db.add_all([
            m.Onboarding(user_id=user.id, step=2),
            m.Setting(user_id=user.id),
            m.EmailVerification(user_id=user.id, code_hash=code_hash(code),
                                expires_at=int(time.time()) + EMAIL_OTP_TTL),
        ])
        dispatch_email_code(email, code)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    return {"message": "Verification code sent.", "email": email,
            **({"demo_otp": code} if settings.demo_mode else {})}


@router.post("/email/send-otp")
def resend_email_code(body: EmailIn, db: Session = Depends(get_db)):
    email = str(body.email).lower()
    user = db.scalar(select(m.User).where(m.User.email == email))
    verification = db.get(m.EmailVerification, user.id) if user else None
    response = {"message": "If that email needs verification, a new code has been sent."}
    if not user or not verification or verification.verified:
        return response

    code = new_email_code()
    verification.code_hash = code_hash(code)
    verification.expires_at = int(time.time()) + EMAIL_OTP_TTL
    verification.attempts = 0
    dispatch_email_code(email, code)
    db.commit()
    if settings.demo_mode:
        response["demo_otp"] = code
    return response


@router.post("/email/verify")
def verify_email(body: EmailVerifyIn, db: Session = Depends(get_db)):
    email = str(body.email).lower()
    user = db.scalar(select(m.User).where(m.User.email == email))
    verification = db.get(m.EmailVerification, user.id) if user else None
    if not user or not verification:
        raise HTTPException(400, "Email or verification code is incorrect.")
    if verification.attempts >= EMAIL_OTP_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many attempts. Request a new verification code.")
    if verification.expires_at is None or verification.expires_at < int(time.time()):
        raise HTTPException(400, "Verification code expired. Request a new code.")
    if verification.code_hash is None or not secrets.compare_digest(code_hash(body.otp), verification.code_hash):
        verification.attempts += 1
        db.commit()
        raise HTTPException(400, "Incorrect verification code.")

    verification.code_hash = None
    verification.expires_at = None
    verification.verified = True
    db.commit()
    return session_out(db, user)


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    users = db.scalars(select(m.User).where(func.lower(m.User.full_name) == " ".join(body.name.split()).lower())).all()
    if not users:
        verify_password(body.password, DUMMY_HASH)
    match = next((u for u in users if (body.role is None or u.role == body.role)
                  and verify_password(body.password, u.password_hash)), None)
    if not match:
        raise HTTPException(401, "Name or password is incorrect.")
    verification = db.get(m.EmailVerification, match.id)
    if verification and not verification.verified:
        raise HTTPException(403, "Verify your email address before signing in.")
    return session_out(db, match)


@router.get("/me")
def me(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return {"user": user_out(user), "onboarding": account_onboarding(db, user)}


@router.post("/logout", status_code=204)
def logout(creds: HTTPAuthorizationCredentials = Depends(bearer), user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    db.merge(m.RevokedToken(jti=decode_token(creds.credentials)["jti"]))
    db.commit()
    return Response(status_code=204)


@router.post("/forgot-password", status_code=202)
def forgot(body: ForgotIn):
    # Same reply whether or not the email exists. Hook up an email service here.
    return {"message": "If that email is registered, a reset link is on its way."}
