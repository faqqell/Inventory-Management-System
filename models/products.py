from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import relationship, synonym

from database import Base


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "purchase_price IS NULL OR purchase_price >= 0",
            name="ck_products_purchase_price_nonnegative",
        ),
        CheckConstraint(
            "selling_price >= 0",
            name="ck_products_selling_price_nonnegative",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(100), nullable=False, unique=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    category_id = Column(
        Integer,
        ForeignKey("categories.id", name="fk_products_category_id_categories"),
        nullable=True,
    )
    purchase_price = Column(Numeric(10, 2), nullable=True)
    selling_price = Column(Numeric(10, 2), nullable=False)
    is_active = Column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    price = synonym("selling_price")
    category = relationship("Category", back_populates="products")
    price_history = relationship("ProductPriceHistory", back_populates="product")


class ProductPriceHistory(Base):
    __tablename__ = "product_price_history"

    id = Column(Integer, primary_key=True)
    product_id = Column(
        Integer,
        ForeignKey(
            "products.id",
            name="fk_product_price_history_product_id_products",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    purchase_price_old = Column(Numeric(10, 2), nullable=True)
    purchase_price_new = Column(Numeric(10, 2), nullable=True)
    selling_price_old = Column(Numeric(10, 2), nullable=True)
    selling_price_new = Column(Numeric(10, 2), nullable=False)
    changed_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    product = relationship("Product", back_populates="price_history")
