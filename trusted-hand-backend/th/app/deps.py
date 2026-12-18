import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import RevokedToken, User
from .security import decode_token
from .services import get_onboarding

bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session has expired. Sign in again.", headers={"WWW-Authenticate": "Bearer"})
    if db.get(RevokedToken, payload["jti"]):
        raise HTTPException(401, "You have signed out. Sign in again.")
    user = db.get(User, int(payload["sub"]))
    if not user:
        raise HTTPException(401, "Account not found. Sign in again.")
    return user


def borrower(user: User = Depends(current_user)) -> User:
    if user.role != "borrower":
        raise HTTPException(403, "This page is for borrowers.")
    return user


def onboarded(user: User = Depends(borrower), db: Session = Depends(get_db)) -> User:
    ob = get_onboarding(db, user.id)
    if not ob or not ob.done:
        raise HTTPException(403, "Finish registration to use this page.")
    return user
