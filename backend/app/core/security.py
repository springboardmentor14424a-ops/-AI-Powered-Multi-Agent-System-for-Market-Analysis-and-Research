from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from .config import settings

try:
    from pwdlib import PasswordHash

    _ARGON2_HASHER = PasswordHash.recommended()
except Exception:
    _ARGON2_HASHER = None

try:
    import jwt as pyjwt
except Exception:
    pyjwt = None

SESSION_COOKIE_NAME = "stockpilot_session"
CSRF_COOKIE_NAME = "stockpilot_csrf"


def normalize_email(raw: str) -> str:
    return raw.strip().lower()


def hash_password(password: str) -> str:
    if _ARGON2_HASHER is not None:
        return _ARGON2_HASHER.hash(password)
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=64,
    ).hex()
    return f"scrypt${salt}${derived}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or stored_hash.startswith("!"):
        return False
    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False
        _, salt, expected_hex = parts
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=16384,
            r=8,
            p=1,
            dklen=64,
        )
        try:
            expected = bytes.fromhex(expected_hex)
        except ValueError:
            return False
        return hmac.compare_digest(actual, expected)

    if _ARGON2_HASHER is not None:
        try:
            return _ARGON2_HASHER.verify(password, stored_hash)
        except Exception:
            return False
    return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * ((4 - len(segment) % 4) % 4)
    return base64.urlsafe_b64decode(segment + pad)


def create_access_token(
    *,
    user_id: str,
    email: str,
    session_id: str,
    ttl_seconds: int | None = None,
) -> str:
    now = int(time.time())
    exp = now + (ttl_seconds or settings.session_ttl_seconds)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "jti": session_id,
        "iat": now,
        "exp": exp,
    }
    if pyjwt is not None:
        return pyjwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

    header_seg = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload_seg = _b64url_encode(json.dumps(payload).encode("utf-8"))
    signing_input = f"{header_seg}.{payload_seg}".encode("ascii")
    sig = hmac.new(settings.jwt_secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_seg}.{payload_seg}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any] | None:
    if pyjwt is not None:
        try:
            claims = pyjwt.decode(
                token,
                settings.jwt_secret_key,
                algorithms=[settings.jwt_algorithm],
            )
            if not claims.get("sub") or not claims.get("jti"):
                return None
            return claims
        except Exception:
            return None

    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.jwt_secret_key.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        if header.get("alg") != "HS256":
            return None
        claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if not claims.get("sub") or not claims.get("jti"):
            return None
        if int(claims.get("exp", 0)) <= int(time.time()):
            return None
        return claims
    except Exception:
        return None
