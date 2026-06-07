"""
auth.py — tenant + user registration and login.

POST /auth/register: creates the Tenant if `tenant_slug` is new (first user
becomes "admin"), or joins an existing tenant as "member". Either way returns
a JWT immediately so the UI can move straight to the workspace.

POST /auth/login: standard OAuth2 password flow — looks the user up by
(tenant_slug, email), verifies the bcrypt hash, returns a tenant-scoped JWT.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.dependencies import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.models.db import Tenant, User
from app.models.schemas import LoginResponse, MeResponse, RegisterRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    tenant = (
        await db.execute(select(Tenant).where(Tenant.slug == body.tenant_slug))
    ).scalar_one_or_none()

    if tenant is None:
        tenant = Tenant(name=body.tenant_name, slug=body.tenant_slug)
        db.add(tenant)
        await db.flush()  # assigns tenant.id without committing
        role = "admin"    # first user of a new tenant is its admin
    else:
        existing = (
            await db.execute(
                select(User).where(User.tenant_id == tenant.id, User.email == body.email)
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email already registered for this tenant")
        role = "member"

    user = User(
        tenant_id=tenant.id,
        email=body.email,
        hashed_password=hash_password(body.password),
        role=role,
    )
    db.add(user)
    await db.commit()

    token = create_access_token(email=user.email, tenant_id=tenant.id)
    return LoginResponse(access_token=token, tenant_slug=tenant.slug, email=user.email)


@router.post("/login", response_model=LoginResponse)
async def login(form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """
    OAuth2PasswordRequestForm only carries `username`/`password`, so we pack
    the tenant slug into `username` as "tenant_slug:email" — the frontend forms
    this string for us. This keeps the standard FastAPI Swagger login UI working.
    """
    try:
        tenant_slug, email = form.username.split(":", 1)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "username must be 'tenant_slug:email'")

    tenant = (await db.execute(select(Tenant).where(Tenant.slug == tenant_slug))).scalar_one_or_none()
    if tenant is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect tenant, email or password")

    user = (
        await db.execute(select(User).where(User.tenant_id == tenant.id, User.email == email))
    ).scalar_one_or_none()
    if user is None or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect tenant, email or password")

    token = create_access_token(email=user.email, tenant_id=tenant.id)
    return LoginResponse(access_token=token, tenant_slug=tenant.slug, email=user.email)


@router.get("/me", response_model=MeResponse)
async def me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    tenant = await db.get(Tenant, user.tenant_id)
    return MeResponse(email=user.email, role=user.role, tenant_slug=tenant.slug, tenant_name=tenant.name)
