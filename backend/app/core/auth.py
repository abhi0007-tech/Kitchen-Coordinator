"""Password sessions and server-verified household and cook permissions."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.auth_schemas import LoginInput
from app.core.config import get_settings
from app.db.session import get_db
from app.features.households.models import Household, LoginSession, Membership, User


router = APIRouter(prefix="/api/auth", tags=["Sign in"])
COOKIE = "kitchen_session"


SESSION_SECONDS = 60 * 60 * 24 * 7


ITERATIONS = 600_000


def password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()
    return f"{ITERATIONS}${salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    iterations, salt, expected = encoded.split("$")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    return hmac.compare_digest(actual, expected)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    login = db.get(LoginSession, token_hash(token)) if token else None
    if not login or login.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(401, "Please sign in.")
    user = db.get(User, login.user_id)
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user


def require_household(household_id: int, user: User, db: Session, *, edit=False):
    membership = db.get(Membership, (household_id, user.id))
    if not membership:
        # Do not reveal whether another household or its records exist.
        raise HTTPException(404, "Household not found.")
    if edit and membership.role != "household":
        raise HTTPException(403, "Only household users can edit this plan.")
    return membership


def user_view(user: User, db: Session):
    from app.demo.integration import decorate_user_view
    memberships = db.execute(
        select(Membership, Household).join(Household, Household.id == Membership.household_id)
        .where(Membership.user_id == user.id).order_by(Household.id)
    ).all()
    return decorate_user_view(db, user.id, {
        "id": user.id, "name": user.name, "email": user.email,
        "households": [{"id": house.id, "name": house.name, "timezone": house.timezone, "role": member.role} for member, house in memberships],
    })


@router.post("/login")
def login(data: LoginInput, response: Response, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    # Still run a password derivation for unknown accounts.
    fallback = f"{ITERATIONS}$unknown-account$" + "0" * 64
    valid = verify_password(data.password, user.password_hash if user else fallback)
    if not user or not valid:
        raise HTTPException(401, "Email or password is incorrect.")
    old_token = request.cookies.get(COOKIE)
    if old_token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(old_token)))
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= datetime.now(timezone.utc)))
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=token_hash(token), user_id=user.id,
                        expires_at=datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS)))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        samesite="strict", secure=get_settings().cookie_secure, path="/api")
    return user_view(user, db)


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_view(user, db)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")


def require_cook(household_id, user, db):
    membership = require_household(household_id, user, db)
    if membership.role != "cook":
        raise HTTPException(403, "Only the assigned cook can record pantry checks and external orders.")
