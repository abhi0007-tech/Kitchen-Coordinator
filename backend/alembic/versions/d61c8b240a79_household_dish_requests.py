"""Household dish requests remain separate from the cook's confirmed menu."""
from alembic import op
import sqlalchemy as sa

revision = 'd61c8b240a79'
down_revision = 'c94b71e25a06'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('meal_entries', sa.Column('requested_recipe_ids', sa.JSON(), server_default='[]', nullable=False))


def downgrade():
    op.drop_column('meal_entries', 'requested_recipe_ids')
