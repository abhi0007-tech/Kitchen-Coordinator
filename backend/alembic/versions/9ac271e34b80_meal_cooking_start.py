"""Persist the cook's start action on the existing meal."""
from alembic import op
import sqlalchemy as sa

revision = '9ac271e34b80'
down_revision = 'f82a19be640d'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('meal_entries', sa.Column('started_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('meal_entries', 'started_at')
