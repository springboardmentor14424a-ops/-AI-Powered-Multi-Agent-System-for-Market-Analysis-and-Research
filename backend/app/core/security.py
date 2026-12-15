import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import User
from app.db.session import get_db

passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(secrets.token_urlsafe(32))
bearer = HTTPBearer(auto_error=False)
Database = Annotated[Session, Depends(get_db)]
ISSUER = "stock-research"
AUDIENCE = "stock-research-api"


def unauthorized():
    return HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})


def signing_key(settings: Settings) -> str:
    key = settings.jwt_secret.get_secret_value() if settings.jwt_secret else ""
    if len(key.encode()) < 32:
        raise HTTPException(503, "Token signing is not configured")
    return key


def access_token(user: User, settings: Settings):
    now = datetime.now(UTC)
    expires = timedelta(minutes=settings.access_token_minutes)
    token = jwt.encode({"sub": str(user.user_id), "iss": ISSUER, "aud": AUDIENCE,
                        "iat": now, "exp": now + expires, "type": "access"},
                       signing_key(settings), algorithm="HS256")
    return {"access_token": token, "token_type": "bearer", "expires_in": int(expires.total_seconds())}


def authenticate(token: str, settings: Settings, db: Session) -> User:
    try:
        claims = jwt.decode(token, signing_key(settings), algorithms=["HS256"], issuer=ISSUER,
                            audience=AUDIENCE, options={"require": ["sub", "iat", "exp", "type"]})
        subject = claims["sub"]
        if (claims["type"] != "access" or not subject.isascii() or not subject.isdecimal()
                or len(subject) > 19 or not 0 < int(subject) <= 2**63 - 1):
            raise unauthorized()
    except (jwt.InvalidTokenError, TypeError, ValueError, OverflowError):
        raise unauthorized() from None
    user = db.get(User, int(subject))
    if user is None:
        raise unauthorized()
    return user


def current_user(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
                 db: Database) -> User:
    if not credentials:
        raise unauthorized()
    return authenticate(credentials.credentials, request.app.state.settings, db)


CurrentUser = Annotated[User, Depends(current_user)]


def search_owner(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    """Public searches need no database. A supplied token must authenticate."""
    if "authorization" not in request.headers:
        yield None
        return
    if not credentials:
        raise unauthorized()
    for db in get_db(request):
        user = authenticate(credentials.credentials, request.app.state.settings, db)
        yield user, db
