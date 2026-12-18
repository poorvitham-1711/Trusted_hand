
import os
import hmac
import hashlib
import secrets

from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")


def generate_verification_code():
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_verification_code(code: str):
    return hmac.new(
        SECRET_KEY.encode(),
        code.encode(),
        hashlib.sha256
    ).hexdigest()


def get_expiry_time():
    return datetime.now(timezone.utc) + timedelta(minutes=10)


def verify_code_hash(code: str, stored_hash: str):
    return hmac.compare_digest(
        hash_verification_code(code),
        stored_hash
    )
