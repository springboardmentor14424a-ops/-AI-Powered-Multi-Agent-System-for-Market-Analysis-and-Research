from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import logging
import secrets
import smtplib

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import PasswordResetToken, User
from ..schemas import (
    ForgotPasswordIn,
    ForgotPasswordOut,
    LoginIn,
    LoginOut,
    RegisterIn,
    RegisterOut,
    ResetPasswordIn,
    SessionOut,
    UserOut,
)
from ..security import DUMMY_HASH, hash_password, verify_password
from ..session import cookie_args, start_session

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_TAKEN = "This email is already registered. Try signing in instead."
BAD_CREDENTIALS = "Incorrect email or password."
INVALID_RESET_TOKEN = "This password reset link is invalid or has expired."


def _token_digest(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _reset_origin(request: Request | None) -> str:
    if request is not None:
        origin = request.headers.get("origin")
        if origin and origin.startswith(("http://localhost:", "http://127.0.0.1:")):
            return origin.rstrip("/")
    return settings.PUBLIC_URL


def _send_reset_email(to_email: str, reset_url: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = "Reset your Stock Analyst password"
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER or "no-reply@stock-analyst.local"
    msg["To"] = to_email
    msg.set_content(
        "We received a request to reset your Stock Analyst password.\n\n"
        f"Open this one-time link (valid for {settings.RESET_TOKEN_EXPIRE_MINUTES} minutes):\n"
        f"{reset_url}\n\n"
        "If you did not request a password reset, you can safely ignore this message."
    )
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
        if settings.SMTP_USE_TLS:
            smtp.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(msg)


def _find_valid_reset_token(db: Session, raw_token: str) -> PasswordResetToken | None:
    digest = _token_digest(raw_token)
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == digest))
    if row is None or row.used_at is not None:
        return None
    if _as_utc(row.expires_at) <= datetime.now(timezone.utc):
        return None
    return row


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two simultaneous sign-ups with the same email
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)

    return RegisterOut(
        message="Registration successful! You can now sign in.",
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=LoginOut)
def login(payload: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))

    # Always run one bcrypt verification so timing doesn't reveal whether the
    # email exists, and use one generic message for both failure cases.
    # Accounts created through social sign-in have no password, so they can never match here.
    has_password = user is not None and user.password_hash is not None
    password_ok = verify_password(
        payload.password, user.password_hash if has_password else DUMMY_HASH
    )
    if not has_password or not password_ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, BAD_CREDENTIALS)

    csrf = start_session(response, user.id)

    return LoginOut(
        message="Signed in successfully.",
        user=UserOut.model_validate(user),
        csrf_token=csrf,
    )


@router.post("/forgot-password", response_model=ForgotPasswordOut)
def forgot_password(
    payload: ForgotPasswordIn,
    request: Request = None,  # type: ignore[assignment]
    db: Session = Depends(get_db),
):
    """Create a one-time, expiring password reset link without leaking account existence."""
    generic_msg = (
        "If an account exists for that email address, a one-time password reset link has been prepared."
    )
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None:
        return ForgotPasswordOut(message=generic_msg)

    now = datetime.now(timezone.utc)
    # Invalidate any earlier unused reset tokens for this user
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )

    raw_token = secrets.token_urlsafe(32)
    token_row = PasswordResetToken(
        user_id=user.id,
        token_hash=_token_digest(raw_token),
        expires_at=now + timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES),
    )
    db.add(token_row)
    db.commit()

    reset_url = f"{_reset_origin(request)}/reset-password?token={raw_token}"

    if settings.SMTP_HOST:
        try:
            _send_reset_email(user.email, reset_url)
        except Exception:
            log.warning("Failed to send password reset email for user %s", user.id, exc_info=True)
        return ForgotPasswordOut(message=generic_msg)

    dev_url = (
        reset_url
        if settings.DEV_RETURN_RESET_LINK
        and settings.PUBLIC_URL.startswith(("http://localhost", "http://127.0.0.1"))
        else None
    )
    return ForgotPasswordOut(message=generic_msg, dev_reset_url=dev_url)


@router.get("/reset-password/validate")
def validate_reset_token(
    token: str = Query(min_length=16, max_length=256),
    db: Session = Depends(get_db),
):
    if _find_valid_reset_token(db, token) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_RESET_TOKEN)
    return {"valid": True}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    row = _find_valid_reset_token(db, payload.token)
    if row is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_RESET_TOKEN)

    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_RESET_TOKEN)

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.password)
    row.used_at = now
    db.commit()
    return {"message": "Your password has been reset. You can now sign in."}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(settings.COOKIE_NAME, **cookie_args())
    response.delete_cookie(settings.CSRF_COOKIE_NAME, **cookie_args())
    return {"message": "Signed out."}


@router.get("/me", response_model=SessionOut)
def me(request: Request, user: User = Depends(get_current_user)):
    """Lets the frontend restore the session after a page reload."""
    return SessionOut(
        user=UserOut.model_validate(user),
        csrf_token=request.cookies.get(settings.CSRF_COOKIE_NAME),
    )
