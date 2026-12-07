"""Select a server-side provider or the isolated demo model for this user."""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.auth import current_user
from app.db.session import get_db
from app.features.households.models import User
from app.integrations.llm import ProviderModel


def get_ai_model(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app.demo.integration import configured_model
    return configured_model(db, user.id, ProviderModel)
