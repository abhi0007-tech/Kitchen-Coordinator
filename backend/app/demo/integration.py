"""Small integration points used by normal sign-in and assistant code."""
from app.core.config import get_settings
from datetime import timedelta
from app.demo.sessions import demo_for_user, metadata
from app.features.households.models import Diner
from sqlalchemy import func, select


def decorate_user_view(db, user_id, view):
    demo = demo_for_user(db, user_id)
    if demo:
        for household in view['households']:
            if household['id'] == demo.household_id:
                household['demo'] = metadata(demo)
                household['demo']['member_count'] = db.scalar(select(func.count()).select_from(Diner).where(Diner.household_id == demo.household_id))
    return view


def model_mode(db, user_id):
    settings = get_settings()
    return settings.demo_ai_mode if demo_for_user(db, user_id) else settings.ai_model_mode


def configured_model(db, user_id, provider_factory):
    # Explicit offline mode; never fall back silently after a provider failure.
    if model_mode(db, user_id) == 'demo':
        from app.demo.model import DemoModel
        return DemoModel()
    return provider_factory()


def request_anchor(db, user_id, actual_today):
    # Only example request interpretation uses the scenario's Thursday.
    demo = demo_for_user(db, user_id)
    return demo.friday - timedelta(days=1) if demo else actual_today
