"""Expand products and add categories and price history.

Revision ID: c4d2e7a91b60
Revises: a7c91e2d4f60
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4d2e7a91b60"
down_revision: Union[str, Sequence[str], None] = "a7c91e2d4f60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_categories_id"), "categories", ["id"], unique=False)

    op.alter_column(
        "products",
        "price",
        new_column_name="selling_price",
        existing_type=sa.Numeric(precision=10, scale=2),
        existing_nullable=False,
    )
    op.add_column(
        "products",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column("category_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column(
            "purchase_price",
            sa.Numeric(precision=10, scale=2),
            nullable=True,
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_products_category_id_categories",
        "products",
        "categories",
        ["category_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_products_purchase_price_nonnegative",
        "products",
        "purchase_price IS NULL OR purchase_price >= 0",
    )
    op.create_check_constraint(
        "ck_products_selling_price_nonnegative",
        "products",
        "selling_price >= 0",
    )

    op.create_table(
        "product_price_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("purchase_price_old", sa.Numeric(10, 2), nullable=True),
        sa.Column("purchase_price_new", sa.Numeric(10, 2), nullable=True),
        sa.Column("selling_price_old", sa.Numeric(10, 2), nullable=True),
        sa.Column("selling_price_new", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_product_price_history_product_id_products",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_product_price_history_product_id"),
        "product_price_history",
        ["product_id"],
        unique=False,
    )
    op.execute(
        """
        INSERT INTO product_price_history (
            product_id,
            purchase_price_old,
            purchase_price_new,
            selling_price_old,
            selling_price_new
        )
        SELECT id, NULL, NULL, NULL, selling_price
        FROM products
        """
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_product_price_history_product_id"),
        table_name="product_price_history",
    )
    op.drop_table("product_price_history")
    op.drop_constraint(
        "ck_products_selling_price_nonnegative",
        "products",
        type_="check",
    )
    op.drop_constraint(
        "ck_products_purchase_price_nonnegative",
        "products",
        type_="check",
    )
    op.drop_constraint(
        "fk_products_category_id_categories",
        "products",
        type_="foreignkey",
    )
    op.drop_column("products", "is_active")
    op.drop_column("products", "purchase_price")
    op.drop_column("products", "category_id")
    op.drop_column("products", "description")
    op.alter_column(
        "products",
        "selling_price",
        new_column_name="price",
        existing_type=sa.Numeric(precision=10, scale=2),
        existing_nullable=False,
    )
    op.drop_index(op.f("ix_categories_id"), table_name="categories")
    op.drop_table("categories")
