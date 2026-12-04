from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from fastapi import HTTPException
import pytest

from app.config import settings
from app.database import SessionLocal, init_db
from app.models import PasswordResetToken, User
from app.routers.auth import forgot_password, reset_password, validate_reset_token
from app.schemas import ForgotPasswordIn, ResetPasswordIn
from app.security import hash_password, verify_password


def test_forgot_and_reset_password_lifecycle(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "DEV_RETURN_RESET_LINK", True)
    monkeypatch.setattr(settings, "PUBLIC_URL", "http://localhost:5173")

    with SessionLocal() as db:
        user = User(
            full_name="Reset Tester",
            email="reset@example.com",
            password_hash=hash_password("OldStr0ng!Pass"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        # Unknown email returns same generic message and never returns a link
        unknown = forgot_password(ForgotPasswordIn(email="nobody@example.com"), request=None, db=db)
        assert unknown.dev_reset_url is None
        assert "If an account exists" in unknown.message

        # Known email prepares a single-use token (stored only as a SHA-256 hash)
        res = forgot_password(ForgotPasswordIn(email="RESET@Example.com"), request=None, db=db)
        assert res.dev_reset_url is not None
        raw_token = parse_qs(urlparse(res.dev_reset_url).query)["token"][0]

        stored = db.query(PasswordResetToken).filter_by(user_id=user.id).one()
        assert stored.token_hash != raw_token
        assert len(stored.token_hash) == 64

        assert validate_reset_token(token=raw_token, db=db) == {"valid": True}

        # Resetting updates password hash and marks token used
        out = reset_password(
            ResetPasswordIn(
                token=raw_token,
                password="NewStr0ng!Pass1",
                confirm_password="NewStr0ng!Pass1",
            ),
            db=db,
        )
        assert "reset" in out["message"].lower()

        db.refresh(user)
        assert verify_password("NewStr0ng!Pass1", user.password_hash)
        assert not verify_password("OldStr0ng!Pass", user.password_hash)

        # Reusing the same token must fail
        with pytest.raises(HTTPException) as exc:
            validate_reset_token(token=raw_token, db=db)
        assert exc.value.status_code == 400


def test_expired_reset_token_is_rejected(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "DEV_RETURN_RESET_LINK", True)

    with SessionLocal() as db:
        user = User(
            full_name="Expired Tester",
            email="expired@example.com",
            password_hash=hash_password("OldStr0ng!Pass"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        res = forgot_password(ForgotPasswordIn(email="expired@example.com"), request=None, db=db)
        raw_token = parse_qs(urlparse(res.dev_reset_url).query)["token"][0]
        row = db.query(PasswordResetToken).filter_by(user_id=user.id).one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

        with pytest.raises(HTTPException) as exc:
            reset_password(
                ResetPasswordIn(
                    token=raw_token,
                    password="NewStr0ng!Pass2",
                    confirm_password="NewStr0ng!Pass2",
                ),
                db=db,
            )
        assert exc.value.status_code == 400


def test_dev_reset_link_hidden_when_disabled(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "DEV_RETURN_RESET_LINK", False)

    with SessionLocal() as db:
        db.add(
            User(
                full_name="Hidden Link User",
                email="hidden@example.com",
                password_hash=hash_password("OldStr0ng!Pass"),
            )
        )
        db.commit()

        known = forgot_password(ForgotPasswordIn(email="hidden@example.com"), request=None, db=db)
        unknown = forgot_password(ForgotPasswordIn(email="other@example.com"), request=None, db=db)
        assert known == unknown
