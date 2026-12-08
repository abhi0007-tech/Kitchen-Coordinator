"""Protect recorded purchase quantities without rewriting their history.

Revision ID: 897ac321d5ef
Revises: 46c0f55abcde
"""

from alembic import op


revision = '897ac321d5ef'
down_revision = '46c0f55abcde'
branch_labels = None
depends_on = None


def upgrade():
    # Validate existing rows. Inconsistent history must be reviewed rather than
    # silently changing ordered, received or cancelled quantities to fit.
    op.create_check_constraint('ck_order_quantity_conservation', 'external_order_lines',
                               'ordered_quantity = outstanding_quantity + received_quantity + cancelled_quantity')
    op.create_check_constraint('ck_cancelled_order_empty', 'external_order_lines',
                               "status <> 'cancelled' OR outstanding_quantity = 0")


def downgrade():
    op.drop_constraint('ck_cancelled_order_empty', 'external_order_lines', type_='check')
    op.drop_constraint('ck_order_quantity_conservation', 'external_order_lines', type_='check')
