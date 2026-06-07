"""
security.py — password hashing (bcrypt) and JWT issuing/verification (HS256).

Identical pattern to day_11_auth_chat / m2_week1_capstone, with one addition:
the JWT payload carries `tenant_id` alongside `sub` (email), which is what
makes every downstream query tenant-scoped.
"""
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import jwt

from app.core.config import settings


def hash_password(plain_password: str) -> str:
    password_bytes = plain_password.encode("utf-8")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(email: str, tenant_id: int) -> str:
    """Issue a JWT whose payload carries both the user (sub) and their tenant."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": email, "tenant_id": tenant_id, "exp": expire}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Raises jose.JWTError on bad signature / expiry — caller maps that to 401."""
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
