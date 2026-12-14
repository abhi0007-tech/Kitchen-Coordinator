"""Household meal defaults and grocery responsibility, with private existing data."""
from alembic import op
import sqlalchemy as sa

revision = 'f82a19be640d'
down_revision = 'e7a19d43b620'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('households', sa.Column('meal_times', sa.JSON(), nullable=False, server_default='{}'))
    op.add_column('households', sa.Column('grocery_purchaser', sa.String(20), nullable=False, server_default='cook'))
    op.create_check_constraint('ck_household_purchaser', 'households', "grocery_purchaser IN ('cook', 'household')")


def downgrade():
    op.drop_constraint('ck_household_purchaser', 'households', type_='check')
    op.drop_column('households', 'grocery_purchaser')
    op.drop_column('households', 'meal_times')
