import os
from pathlib import Path
from datetime import datetime
from typing import List, Optional

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from database import get_db
from models.categories import Category
from models.inventory import Inventory
from models.products import Product, ProductPriceHistory
from models.warehouses import Warehouse
from models.users import User
from models.customers import Customer
from models.operations import (
    IdempotencyKey,
    Order,
    OrderItem,
    Purchase,
    PurchaseItem,
    StockMovement,
    StockTransfer,
)
from auth import create_token, hash_password, require_role, verify_password

app = FastAPI()
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def web_app():
    return FileResponse(STATIC_DIR / "index.html")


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
def create_category(
    category_in: CategoryCreate,
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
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
def create_product(
    product_in: ProductCreate,
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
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
    _user=Depends(require_role("manager")),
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
def archive_product(
    product_id: int,
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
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
def create_warehouse(
    warehouse_in: WarehouseCreate,
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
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
    _user=Depends(require_role("manager")),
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


class LoginRequest(BaseModel):
    username: str
    password: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="viewer", pattern="^(viewer|manager|admin)$")


class CustomerCreate(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None


class CustomerResponse(BaseModel):
    id: int
    name: str
    email: Optional[str]
    phone: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class OperationItem(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    unit_price: Optional[float] = Field(default=None, ge=0)
    unit_cost: Optional[float] = Field(default=None, ge=0)


class PurchaseCreate(BaseModel):
    warehouse_id: int
    supplier: str
    items: List[OperationItem]


class PurchaseResponse(BaseModel):
    id: int
    warehouse_id: int
    supplier: str
    status: str

    model_config = ConfigDict(from_attributes=True)


class OrderCreate(BaseModel):
    customer_id: int
    warehouse_id: int
    items: List[OperationItem]


class OrderResponse(BaseModel):
    id: int
    customer_id: int
    warehouse_id: int
    status: str

    model_config = ConfigDict(from_attributes=True)


class StockMovementCreate(BaseModel):
    product_id: int
    warehouse_id: int
    movement_type: str = Field(pattern="^(in|out|adjustment)$")
    quantity: int = Field(gt=0)
    reference: Optional[str] = None


class StockMovementResponse(BaseModel):
    id: int
    product_id: int
    warehouse_id: int
    movement_type: str
    quantity: int
    reference: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class StockTransferCreate(BaseModel):
    product_id: int
    source_warehouse_id: int
    destination_warehouse_id: int
    quantity: int = Field(gt=0)


class StockTransferResponse(BaseModel):
    id: int
    product_id: int
    source_warehouse_id: int
    destination_warehouse_id: int
    quantity: int

    model_config = ConfigDict(from_attributes=True)


def _idempotency_result(
    db: Session,
    request: Request,
    idempotency_key: Optional[str],
):
    if not idempotency_key:
        return None
    existing = (
        db.query(IdempotencyKey)
        .filter(
            IdempotencyKey.key == idempotency_key,
            IdempotencyKey.method == request.method,
            IdempotencyKey.path == request.url.path,
        )
        .first()
    )
    if existing:
        return JSONResponse(
            status_code=existing.status_code,
            content=__import__("json").loads(existing.response_body),
        )
    return None


def _save_idempotency(
    db: Session,
    request: Request,
    idempotency_key: Optional[str],
    status_code: int,
    body,
) -> None:
    if idempotency_key:
        import json

        db.add(
            IdempotencyKey(
                key=idempotency_key,
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                response_body=json.dumps(body),
            )
        )
        db.commit()


@app.post("/auth/register", response_model=AuthResponse)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == user_in.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    bootstrap = db.query(User).count() == 0
    role = "admin" if bootstrap else "viewer"
    user = User(
        username=user_in.username,
        password_hash=hash_password(user_in.password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthResponse(access_token=create_token(user), role=user.role)


@app.post("/auth/login", response_model=AuthResponse)
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == credentials.username).first()
    if user is None or not user.is_active or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return AuthResponse(access_token=create_token(user), role=user.role)


@app.post("/users", response_model=AuthResponse, status_code=201)
def create_user(
    user_in: UserCreate,
    db: Session = Depends(get_db),
    _user=Depends(require_role("admin")),
):
    if db.query(User).filter(User.username == user_in.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    user = User(
        username=user_in.username,
        password_hash=hash_password(user_in.password),
        role=user_in.role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthResponse(access_token=create_token(user), role=user.role)


@app.post("/customers", response_model=CustomerResponse, status_code=201)
def create_customer(
    customer: CustomerCreate,
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
    if customer.email and db.query(Customer).filter(Customer.email == customer.email).first():
        raise HTTPException(status_code=409, detail="Customer email already exists")
    record = Customer(**customer.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@app.get("/customers", response_model=List[CustomerResponse])
def list_customers(db: Session = Depends(get_db)):
    return db.query(Customer).order_by(Customer.id).all()


@app.get("/purchases", response_model=List[PurchaseResponse])
def list_purchases(db: Session = Depends(get_db)):
    return db.query(Purchase).order_by(Purchase.id).all()


@app.post("/purchases", response_model=PurchaseResponse, status_code=201)
def create_purchase(
    purchase_in: PurchaseCreate,
    request: Request,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
    replay = _idempotency_result(db, request, idempotency_key)
    if replay:
        return replay
    if not purchase_in.items:
        raise HTTPException(status_code=422, detail="Purchase must contain at least one item")
    if db.get(Warehouse, purchase_in.warehouse_id) is None:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    purchase = Purchase(
        warehouse_id=purchase_in.warehouse_id,
        supplier=purchase_in.supplier,
        status="received",
    )
    db.add(purchase)
    db.flush()
    for item in purchase_in.items:
        product = db.get(Product, item.product_id)
        if product is None:
            db.rollback()
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        cost = item.unit_cost if item.unit_cost is not None else product.purchase_price or 0
        db.add(PurchaseItem(
            purchase_id=purchase.id,
            product_id=item.product_id,
            quantity=item.quantity,
            unit_cost=cost,
        ))
        inventory = db.query(Inventory).filter(
            Inventory.product_id == item.product_id,
            Inventory.warehouse_id == purchase_in.warehouse_id,
        ).first()
        if inventory is None:
            inventory = Inventory(
                product_id=item.product_id,
                warehouse_id=purchase_in.warehouse_id,
                quantity_on_hand=item.quantity,
                quantity_reserved=0,
            )
            db.add(inventory)
        else:
            inventory.quantity_on_hand += item.quantity
    db.commit()
    db.refresh(purchase)
    body = PurchaseResponse.model_validate(purchase).model_dump()
    _save_idempotency(db, request, idempotency_key, 201, body)
    return purchase


@app.post("/orders", response_model=OrderResponse, status_code=201)
def create_order(
    order_in: OrderCreate,
    request: Request,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
    replay = _idempotency_result(db, request, idempotency_key)
    if replay:
        return replay
    if not order_in.items:
        raise HTTPException(status_code=422, detail="Order must contain at least one item")
    if db.get(Customer, order_in.customer_id) is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    if db.get(Warehouse, order_in.warehouse_id) is None:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    order = Order(
        customer_id=order_in.customer_id,
        warehouse_id=order_in.warehouse_id,
        status="completed",
    )
    db.add(order)
    db.flush()
    for item in order_in.items:
        product = db.get(Product, item.product_id)
        if product is None:
            db.rollback()
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        inventory = db.query(Inventory).filter(
            Inventory.product_id == item.product_id,
            Inventory.warehouse_id == order_in.warehouse_id,
        ).first()
        if inventory is None or inventory.quantity_on_hand - inventory.quantity_reserved < item.quantity:
            db.rollback()
            raise HTTPException(status_code=409, detail="Insufficient available inventory")
        inventory.quantity_on_hand -= item.quantity
        db.add(OrderItem(
            order_id=order.id,
            product_id=item.product_id,
            quantity=item.quantity,
            unit_price=item.unit_price if item.unit_price is not None else product.selling_price,
        ))
    db.commit()
    db.refresh(order)
    body = OrderResponse.model_validate(order).model_dump()
    _save_idempotency(db, request, idempotency_key, 201, body)
    return order


@app.get("/orders", response_model=List[OrderResponse])
def list_orders(db: Session = Depends(get_db)):
    return db.query(Order).order_by(Order.id).all()


@app.post("/stock/movements", response_model=StockMovementResponse, status_code=201)
def create_stock_movement(
    movement_in: StockMovementCreate,
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
    if db.get(Product, movement_in.product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    if db.get(Warehouse, movement_in.warehouse_id) is None:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    inventory = db.query(Inventory).filter(
        Inventory.product_id == movement_in.product_id,
        Inventory.warehouse_id == movement_in.warehouse_id,
    ).first()
    if inventory is None:
        inventory = Inventory(
            product_id=movement_in.product_id,
            warehouse_id=movement_in.warehouse_id,
            quantity_on_hand=0,
            quantity_reserved=0,
        )
        db.add(inventory)
        db.flush()
    if movement_in.movement_type == "in":
        inventory.quantity_on_hand += movement_in.quantity
    elif movement_in.movement_type == "out":
        if inventory.quantity_on_hand - inventory.quantity_reserved < movement_in.quantity:
            db.rollback()
            raise HTTPException(status_code=409, detail="Insufficient available inventory")
        inventory.quantity_on_hand -= movement_in.quantity
    else:
        inventory.quantity_on_hand = movement_in.quantity
        if inventory.quantity_reserved > inventory.quantity_on_hand:
            db.rollback()
            raise HTTPException(status_code=409, detail="Adjustment would invalidate reservations")

    movement = StockMovement(**movement_in.model_dump())
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return movement


@app.get("/stock/movements", response_model=List[StockMovementResponse])
def list_stock_movements(db: Session = Depends(get_db)):
    return db.query(StockMovement).order_by(StockMovement.id).all()


@app.post("/stock/transfers", response_model=StockTransferResponse, status_code=201)
def create_stock_transfer(
    transfer_in: StockTransferCreate,
    request: Request,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    _user=Depends(require_role("manager")),
):
    replay = _idempotency_result(db, request, idempotency_key)
    if replay:
        return replay
    if transfer_in.source_warehouse_id == transfer_in.destination_warehouse_id:
        raise HTTPException(status_code=422, detail="Source and destination warehouses must differ")
    source = db.query(Inventory).filter(
        Inventory.product_id == transfer_in.product_id,
        Inventory.warehouse_id == transfer_in.source_warehouse_id,
    ).first()
    if source is None or source.quantity_on_hand - source.quantity_reserved < transfer_in.quantity:
        db.rollback()
        raise HTTPException(status_code=409, detail="Insufficient available inventory")
    destination = db.query(Inventory).filter(
        Inventory.product_id == transfer_in.product_id,
        Inventory.warehouse_id == transfer_in.destination_warehouse_id,
    ).first()
    if destination is None:
        destination = Inventory(
            product_id=transfer_in.product_id,
            warehouse_id=transfer_in.destination_warehouse_id,
            quantity_on_hand=transfer_in.quantity,
            quantity_reserved=0,
        )
        db.add(destination)
    else:
        destination.quantity_on_hand += transfer_in.quantity
    source.quantity_on_hand -= transfer_in.quantity
    transfer = StockTransfer(**transfer_in.model_dump())
    db.add(transfer)
    db.commit()
    db.refresh(transfer)
    body = StockTransferResponse.model_validate(transfer).model_dump()
    _save_idempotency(db, request, idempotency_key, 201, body)
    return transfer


@app.get("/stock/transfers", response_model=List[StockTransferResponse])
def list_stock_transfers(db: Session = Depends(get_db)):
    return db.query(StockTransfer).order_by(StockTransfer.id).all()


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
