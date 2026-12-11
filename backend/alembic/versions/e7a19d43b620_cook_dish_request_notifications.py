"""Version dish requests and persist each cook's read state."""
from alembic import op
import sqlalchemy as sa

revision = 'e7a19d43b620'
down_revision = 'd61c8b240a79'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('meal_entries', sa.Column('request_revision', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('meal_entries', sa.Column('request_updated_at', sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint('ck_meal_request_revision', 'meal_entries', 'request_revision >= 0')
    # Existing requests are available in the inbox; their original send time is unknown.
    op.execute("UPDATE meal_entries SET request_revision = 1 WHERE json_array_length(requested_recipe_ids) > 0")
    op.create_table('dish_request_seen',
        sa.Column('meal_id', sa.Integer(), sa.ForeignKey('meal_entries.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('request_revision', sa.Integer(), nullable=False),
        sa.CheckConstraint('request_revision > 0', name='ck_seen_request_revision'))


def downgrade():
    op.drop_table('dish_request_seen')
    op.drop_constraint('ck_meal_request_revision', 'meal_entries', type_='check')
    op.drop_column('meal_entries', 'request_updated_at')
    op.drop_column('meal_entries', 'request_revision')
