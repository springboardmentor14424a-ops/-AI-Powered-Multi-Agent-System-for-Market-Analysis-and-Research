from functools import lru_cache
from typing import Annotated, Literal

import jwt
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, TypeAdapter, ValidationError
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.security import CurrentUser, Database, access_token, dummy_hash, passwords, signing_key, unauthorized
from app.db.models import ExternalIdentity, User

router = APIRouter(prefix="/auth", tags=["Authentication"])


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Annotated[EmailStr, Field(max_length=255)]
    password: Annotated[SecretStr, Field(min_length=1, max_length=1024)]


class Registration(Credentials):
    password: Annotated[SecretStr, Field(min_length=12, max_length=1024)]


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: int
    email: str


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int


def by_email(db, email):
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


@router.post("/register", status_code=201)
def register(body: Registration, db: Database) -> Account:
    email = body.email.lower()
    if by_email(db, email):
        raise HTTPException(409, "Email already registered")
    user = User(email=email, password_hash=passwords.hash(body.password.get_secret_value()))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered") from None
    return Account.model_validate(user)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Database) -> Token:
    user = by_email(db, body.email)
    hashed = user.password_hash if user and user.password_hash else dummy_hash
    try:
        valid = passwords.verify(body.password.get_secret_value(), hashed)
    except (UnknownHashError, ValueError):
        valid = False
    if not valid or not user or not user.password_hash:
        raise unauthorized()
    response.headers["Cache-Control"] = "no-store"
    return Token(**access_token(user, request.app.state.settings))


@router.get("/me")
def me(user: CurrentUser) -> Account:
    return Account.model_validate(user)


class IdentityToken(BaseModel):
    id_token: Annotated[SecretStr, Field(min_length=1, max_length=16384)]


@lru_cache(maxsize=2)
def provider_keys(url):
    return jwt.PyJWKClient(url, timeout=5)


@router.post("/oidc/{provider}")
def oidc(provider: Literal["google", "apple"], body: IdentityToken, request: Request,
         response: Response, db: Database) -> Token:
    settings = request.app.state.settings
    signing_key(settings)
    if provider == "google":
        issuer, keys, audience = "https://accounts.google.com", "https://www.googleapis.com/oauth2/v3/certs", settings.google_client_id
    else:
        issuer, keys, audience = "https://appleid.apple.com", "https://appleid.apple.com/auth/keys", settings.apple_client_id
    if not audience:
        raise HTTPException(503, "Identity provider is not configured")
    raw = body.id_token.get_secret_value()
    try:
        key = provider_keys(keys).get_signing_key_from_jwt(raw)
        claims = jwt.decode(raw, key.key, algorithms=["RS256"], audience=audience,
                            issuer=[issuer, "accounts.google.com"] if provider == "google" else issuer,
                            options={"require": ["iss", "aud", "sub", "exp", "iat"], "strict_aud": True})
        if not 0 < len(claims["sub"]) <= 255 or claims.get("azp", audience) != audience:
            raise unauthorized()
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "Identity verification unavailable") from None
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
        raise unauthorized() from None
    identity_key = (provider, claims["sub"])
    identity = db.get(ExternalIdentity, identity_key)
    if identity:
        user = db.get(User, identity.user_id)
    else:
        if claims.get("email_verified") not in (True, "true"):
            raise unauthorized()
        try:
            email = TypeAdapter(Annotated[EmailStr, Field(max_length=255)]).validate_python(claims.get("email")).lower()
        except ValidationError:
            raise unauthorized() from None
        if by_email(db, email):
            raise HTTPException(409, "Email already registered with another sign-in method")
        user = User(email=email)
        db.add(user)
        try:
            db.flush()
            db.add(ExternalIdentity(provider=provider, subject=claims["sub"], user_id=user.user_id))
            db.commit()
        except IntegrityError:
            db.rollback()
            identity = db.get(ExternalIdentity, identity_key)
            if not identity:
                raise HTTPException(409, "Email already registered") from None
            user = db.get(User, identity.user_id)
    response.headers["Cache-Control"] = "no-store"
    return Token(**access_token(user, settings))
