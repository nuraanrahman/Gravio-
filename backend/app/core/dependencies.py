"""
dependencies.py — FastAPI dependency that turns a Bearer JWT into the current
(User, tenant_id) pair. Every protected route depends on this; it is the single
choke point that guarantees tenant isolation end-to-end.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import decode_access_token
from app.models.db import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

_CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_access_token(token)
    except JWTError:
        raise _CREDENTIALS_ERROR

    email = payload.get("sub")
    tenant_id = payload.get("tenant_id")
    if email is None or tenant_id is None:
        raise _CREDENTIALS_ERROR

    user = (
        await db.execute(
            select(User).where(User.email == email, User.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if user is None:
        raise _CREDENTIALS_ERROR

    return user
