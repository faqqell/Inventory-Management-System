import os
from typing import List

import psycopg
from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from database import get_db
from models.inventory import Inventory
from models.products import Product

app = FastAPI()


class ProductCreate(BaseModel):
    sku: str
    name: str
    price: float


class ProductResponse(BaseModel):
    id: int
    sku: str
    name: str
    price: float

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


@app.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(product_in: ProductCreate, db: Session = Depends(get_db)):
    existing_product = db.query(Product).filter(Product.sku == product_in.sku).first()
    if existing_product:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Product with this SKU already exists"
        )
    
    db_product = Product(
        sku=product_in.sku,
        name=product_in.name,
        price=product_in.price
    )
    
    db.add(db_product)
    db.commit()
    db.refresh(db_product)
    
    return db_product


@app.get("/products", response_model=List[ProductResponse])
def get_products(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    products = db.query(Product).offset(skip).limit(limit).all()
    return products


@app.get("/inventory", response_model=List[InventoryResponse])
def get_inventory(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return db.query(Inventory).offset(skip).limit(limit).all()


@app.post(
    "/inventory/reservations",
    response_model=InventoryResponse,
)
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