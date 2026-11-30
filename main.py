import os
from datetime import datetime
from typing import List, Optional

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, status
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from database import get_db
from models.categories import Category
from models.inventory import Inventory
from models.products import Product, ProductPriceHistory
from models.warehouses import Warehouse

app = FastAPI()


class ProductCreate(BaseModel):
    sku: str
    name: str
    selling_price: float = Field(
        ge=0, validation_alias=AliasChoices("selling_price", "price")
    )
    purchase_price: Optional[float] = Field(default=None, ge=0)
    description: Optional[str] = None
    category_id: Optional[int] = None


class ProductUpdate(BaseModel):
    sku: Optional[str] = None
    name: Optional[str] = None
    selling_price: Optional[float] = Field(
        default=None,
        ge=0,
        validation_alias=AliasChoices("selling_price", "price"),
    )
    purchase_price: Optional[float] = Field(default=None, ge=0)
    description: Optional[str] = None
    category_id: Optional[int] = None


class ProductResponse(BaseModel):
    id: int
    sku: str
    name: str
    description: Optional[str]
    category_id: Optional[int]
    purchase_price: Optional[float]
    selling_price: float
    price: float
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class PriceHistoryResponse(BaseModel):
    id: int
    product_id: int
    purchase_price_old: Optional[float]
    purchase_price_new: Optional[float]
    selling_price_old: Optional[float]
    selling_price_new: float
    changed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CategoryCreate(BaseModel):
    name: str
    description: Optional[str] = None


class CategoryResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class WarehouseCreate(BaseModel):
    name: str
    location: Optional[str] = None


class WarehouseResponse(BaseModel):
    id: int
    name: str
    location: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class InventoryResponse(BaseModel):
    id: int
    product_id: int
    warehouse_id: int
    quantity_on_hand: int
    quantity_reserved: int
    quantity_available: int

    model_config = ConfigDict(from_attributes=True)


class InventoryReservationCreate(BaseModel):
    product_id: int
    warehouse_id: int
    quantity: int = Field(gt=0)


def _require_category(db: Session, category_id: Optional[int]) -> None:
    if category_id is not None and db.get(Category, category_id) is None:
        raise HTTPException(status_code=404, detail="Category not found")


@app.post(
    "/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(category_in: CategoryCreate, db: Session = Depends(get_db)):
    if db.query(Category).filter(Category.name == category_in.name).first():
        raise HTTPException(status_code=409, detail="Category name already exists")

    category = Category(**category_in.model_dump())
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@app.get("/categories", response_model=List[CategoryResponse])
def get_categories(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return db.query(Category).order_by(Category.id).offset(skip).limit(limit).all()


@app.post(
    "/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product(product_in: ProductCreate, db: Session = Depends(get_db)):
    if db.query(Product).filter(Product.sku == product_in.sku).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Product with this SKU already exists",
        )
    _require_category(db, product_in.category_id)

    product = Product(**product_in.model_dump())
    db.add(product)
    db.flush()
    db.add(
        ProductPriceHistory(
            product_id=product.id,
            purchase_price_new=product.purchase_price,
            selling_price_new=product.selling_price,
        )
    )
    db.commit()
    db.refresh(product)
    return product


@app.get("/products", response_model=List[ProductResponse])
def get_products(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    include_archived: bool = False,
    db: Session = Depends(get_db),
):
    query = db.query(Product)
    if not include_archived:
        query = query.filter(Product.is_active.is_(True))
    return query.order_by(Product.id).offset(skip).limit(limit).all()


@app.patch("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: int,
    product_in: ProductUpdate,
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    changes = product_in.model_dump(exclude_unset=True)
    for field in ("sku", "name", "selling_price"):
        if field in changes and changes[field] is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")

    if "sku" in changes and (
        db.query(Product)
        .filter(Product.sku == changes["sku"], Product.id != product_id)
        .first()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Product with this SKU already exists",
        )
    if "category_id" in changes:
        _require_category(db, changes["category_id"])

    old_purchase_price = product.purchase_price
    old_selling_price = product.selling_price
    for field, value in changes.items():
        setattr(product, field, value)

    if (
        product.purchase_price != old_purchase_price
        or product.selling_price != old_selling_price
    ):
        db.add(
            ProductPriceHistory(
                product_id=product.id,
                purchase_price_old=old_purchase_price,
                purchase_price_new=product.purchase_price,
                selling_price_old=old_selling_price,
                selling_price_new=product.selling_price,
            )
        )

    db.commit()
    db.refresh(product)
    return product


@app.post("/products/{product_id}/archive", response_model=ProductResponse)
def archive_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    product.is_active = False
    db.commit()
    db.refresh(product)
    return product


@app.get(
    "/products/{product_id}/price-history",
    response_model=List[PriceHistoryResponse],
)
def get_product_price_history(product_id: int, db: Session = Depends(get_db)):
    if db.get(Product, product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return (
        db.query(ProductPriceHistory)
        .filter(ProductPriceHistory.product_id == product_id)
        .order_by(ProductPriceHistory.changed_at, ProductPriceHistory.id)
        .all()
    )


@app.post(
    "/warehouses",
    response_model=WarehouseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_warehouse(warehouse_in: WarehouseCreate, db: Session = Depends(get_db)):
    if db.query(Warehouse).filter(Warehouse.name == warehouse_in.name).first():
        raise HTTPException(status_code=409, detail="Warehouse name already exists")

    warehouse = Warehouse(**warehouse_in.model_dump())
    db.add(warehouse)
    db.commit()
    db.refresh(warehouse)
    return warehouse


@app.get("/warehouses", response_model=List[WarehouseResponse])
def get_warehouses(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return db.query(Warehouse).order_by(Warehouse.id).offset(skip).limit(limit).all()


@app.get("/inventory", response_model=List[InventoryResponse])
def get_inventory(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return db.query(Inventory).offset(skip).limit(limit).all()


@app.post("/inventory/reservations", response_model=InventoryResponse)
def reserve_inventory(
    reservation: InventoryReservationCreate,
    db: Session = Depends(get_db),
):
    result = db.execute(
        update(Inventory)
        .where(
            Inventory.product_id == reservation.product_id,
            Inventory.warehouse_id == reservation.warehouse_id,
            Inventory.quantity_on_hand - Inventory.quantity_reserved
            >= reservation.quantity,
        )
        .values(
            quantity_reserved=Inventory.quantity_reserved + reservation.quantity
        )
    )

    if result.rowcount:
        db.commit()
        return (
            db.query(Inventory)
            .filter(
                Inventory.product_id == reservation.product_id,
                Inventory.warehouse_id == reservation.warehouse_id,
            )
            .one()
        )

    db.rollback()
    inventory = (
        db.query(Inventory)
        .filter(
            Inventory.product_id == reservation.product_id,
            Inventory.warehouse_id == reservation.warehouse_id,
        )
        .first()
    )
    if inventory is None:
        raise HTTPException(status_code=404, detail="Inventory record not found")

    raise HTTPException(status_code=409, detail="Insufficient available inventory")


def main() -> None:
    with psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "inventory"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT version()")
            version = cursor.fetchone()[0]

    print(f"Connected to PostgreSQL: {version}")


if __name__ == "__main__":
    main()
