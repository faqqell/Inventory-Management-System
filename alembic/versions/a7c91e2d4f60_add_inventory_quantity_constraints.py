"""Add inventory quantity constraints.

Revision ID: a7c91e2d4f60
Revises: 44cb219c1c41
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op


revision: str = "a7c91e2d4f60"
down_revision: Union[str, Sequence[str], None] = "44cb219c1c41"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_inventory_quantity_on_hand_nonnegative",
        "inventory",
        "quantity_on_hand >= 0",
    )
    op.create_check_constraint(
        "ck_inventory_quantity_reserved_nonnegative",
        "inventory",
        "quantity_reserved >= 0",
    )
    op.create_check_constraint(
        "ck_inventory_reserved_not_exceed_on_hand",
        "inventory",
        "quantity_reserved <= quantity_on_hand",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_inventory_reserved_not_exceed_on_hand",
        "inventory",
        type_="check",
    )
    op.drop_constraint(
        "ck_inventory_quantity_reserved_nonnegative",
        "inventory",
        type_="check",
    )
    op.drop_constraint(
        "ck_inventory_quantity_on_hand_nonnegative",
        "inventory",
        type_="check",
    )
