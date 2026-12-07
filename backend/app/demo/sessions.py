"""Demo capability lookup and login issuance."""
import secrets
from sqlalchemy import delete, or_, select
from app.features.households.models import LoginSession, User
from app.core.config import get_settings
from app.demo.models import DemoSession

def demo_for_user(db, user_id):
    return db.scalar(select(DemoSession).where(or_(DemoSession.owner_id == user_id, DemoSession.cook_id == user_id)))


def metadata(row):
    return {'friday': row.friday.isoformat(), 'saturday': row.saturday.isoformat(),
            'expires_at': row.expires_at.isoformat(), 'isolated': True}


def issue_login(db, request, response, row):
    from app.core.auth import COOKIE, SESSION_SECONDS, token_hash, user_view
    old = request.cookies.get(COOKIE)
    if old:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(old)))
    user_id = row.owner_id if row.active_role == 'household' else row.cook_id
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=token_hash(token), user_id=user_id, expires_at=row.expires_at))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite='strict',
                        secure=get_settings().cookie_secure, path='/api')
    return user_view(db.get(User, user_id), db)


