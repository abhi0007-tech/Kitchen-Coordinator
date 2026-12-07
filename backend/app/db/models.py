"""Import each model once so Alembic and CLI tools share complete metadata."""
from app.features.households import models as households
from app.features.meal_planning import models as meal_planning
from app.features.recipes import models as recipes
from app.features.pantry import models as pantry
from app.features.groceries import models as groceries
from app.ai import models as ai
from app.demo import models as demo
