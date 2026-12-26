from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.mailer import send_email
from app.ratelimit import RateLimiter, client_ip
from app.services.password_reset import create_reset_token, reset_password

router = APIRouter(prefix="/auth", tags=["password"])

forgot_by_ip = RateLimiter(5, 900)
forgot_by_email = RateLimiter(3, 3600)
reset_by_ip = RateLimiter(10, 900)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(max_length=100)
    password: str = Field(min_length=8, max_length=128)


@router.post("/forgot-password")
def forgot(
    data: ForgotIn,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    forgot_by_ip.check(client_ip(request))
    forgot_by_email.check(data.email.lower())

    token = create_reset_token(db, data.email)
    if token:
        link = f"{settings.base_url}/reset-password#{token}"
        background.add_task(
            send_email, data.email, "Reset your password",
            f"Open this link within 30 minutes:\n\n{link}",
        )
    return {"message": "If that email is registered, a reset link is on its way."}


@router.post("/reset-password")
def reset(data: ResetIn, request: Request, db: Session = Depends(get_db)):
    reset_by_ip.check(client_ip(request))
    if not reset_password(db, data.token, data.password):
        raise HTTPException(status_code=400, detail="Link is invalid or expired")
    return {"message": "Password changed"}