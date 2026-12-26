from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models import User
from app.ratelimit import RateLimiter, client_ip
from app.schemas.user import LoginIn, UserCreate, UserOut
from app.security import TOKEN_MINUTES, create_access_token
from app.services.auth import authenticate_user, register_user

router = APIRouter(prefix="/auth", tags=["auth"])

login_by_account = RateLimiter(10, 300)  # 10 tries per 5 minutes per IP + email
login_by_ip = RateLimiter(40, 300)
register_by_ip = RateLimiter(10, 600)


@router.post("/register", response_model=UserOut, status_code=201)
def register(data: UserCreate, request: Request, db: Session = Depends(get_db)):
    register_by_ip.check(client_ip(request))
    user = register_user(db, data)
    if user is None:
        raise HTTPException(status_code=409, detail="Email already registered")
    return user


@router.post("/login", response_model=UserOut)
def login(
    data: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ip = client_ip(request)
    account_key = f"{ip}:{data.email.lower()}"
    login_by_ip.check(ip)
    login_by_account.check(account_key)

    user = authenticate_user(db, data.email, data.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Wrong email or password")

    login_by_account.clear(account_key)
    response.set_cookie(
        key="access_token",
        value=create_access_token(user.id),
        max_age=TOKEN_MINUTES * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return user


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie("access_token")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/admin-check")
def admin_check(user: User = Depends(require_admin)):
    return {"message": f"Welcome, admin {user.full_name}"}