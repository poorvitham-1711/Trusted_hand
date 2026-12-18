import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import models as m
from .database import Base, SessionLocal, engine
from .schemas import RegisterIn
from .security import hash_password


def main():
    parser = argparse.ArgumentParser(description="Provision a Trusted Hand admin account.")
    parser.add_argument("--name", required=True, help="Admin's full name")
    parser.add_argument("--email", required=True, help="Admin's email address")
    args = parser.parse_args()

    password = getpass("Admin password: ")
    try:
        account = RegisterIn(full_name=args.name, email=args.email, password=password,
                             confirm_password=password)
    except ValidationError as exc:
        parser.error(exc.errors()[0]["msg"])

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(m.User).where(m.User.email == str(account.email).lower())):
            parser.error("An account with that email already exists.")
        admin = m.User(full_name=account.full_name, email=str(account.email).lower(),
                       role="admin", password_hash=hash_password(password))
        db.add(admin)
        try:
            db.flush()
            db.add(m.EmailVerification(user_id=admin.id, verified=True))
            db.commit()
        except IntegrityError:
            db.rollback()
            parser.error("An account with that email already exists.")
    print("Admin account provisioned. Sign in using the Admin role.")


if __name__ == "__main__":
    main()
