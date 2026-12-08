"""Shared hourly assistant usage reservations.

Revision ID: b83a32f906d1
Revises: 897ac321d5ef
"""

from alembic import op
import sqlalchemy as sa


revision = 'b83a32f906d1'
down_revision = '897ac321d5ef'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('ai_usage_windows',
        sa.Column('scope_key', sa.String(80), nullable=False),
        sa.Column('window_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reserved_calls', sa.Integer(), nullable=False),
        sa.CheckConstraint('reserved_calls >= 0', name='ck_ai_reserved_calls'),
        sa.PrimaryKeyConstraint('scope_key', 'window_start'))


def downgrade():
    op.drop_table('ai_usage_windows')
