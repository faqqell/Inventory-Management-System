# Inventory Management System

A small inventory management API built with FastAPI, SQLAlchemy, Alembic, and PostgreSQL.

It also includes a responsive web interface served by the FastAPI application.

## Features

- Create and list products
- Categorize products and store descriptions, purchase prices, and selling prices
- Archive products without deleting their records or price history
- Record and query product price changes
- Create and list warehouses
- Prevent duplicate products by SKU
- Authenticate users with bearer tokens and enforce role-based permissions
- Create customers, purchases, orders, stock movements, and stock transfers
- Replay mutations safely with the `Idempotency-Key` header
- Run Redis alongside PostgreSQL for cache and coordination integrations
- Track inventory by product and warehouse
- Calculate available stock (`quantity_on_hand - quantity_reserved`)
- Reserve inventory atomically
- Protect inventory quantities with database constraints
- Use a responsive web interface to manage the catalogue, locations, stock, customers, and activity

## Project Structure

```text
main.py                 FastAPI application and API endpoints
static/                 Responsive inventory web interface
database.py             SQLAlchemy database engine and session dependency
models/                 Product, warehouse, and inventory models
alembic/                Database migrations
docker-compose.yml      PostgreSQL 16 development database
tests/                  API and inventory constraint tests
```

## Requirements

- Python 3.9+
- Docker with Docker Compose
- FastAPI
- Uvicorn
- SQLAlchemy
- Alembic
- psycopg with its binary package
- Pytest (for the test suite)

## Installation

Create a virtual environment and install the Python dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install fastapi uvicorn sqlalchemy psycopg psycopg-binary alembic pytest httpx
```

Start PostgreSQL:

```bash
docker compose up -d
```

The database is available at:

- Host: `localhost`
- Port: `5432`
- Database: `inventory`
- User: `postgres`
- Password: `postgres`

## Database Setup

Apply all migrations:

```bash
alembic upgrade head
```

To undo the latest migration:

```bash
alembic downgrade -1
```

## Running the API

Start the development server:

```bash
uvicorn main:app --reload
```

The API will be available at:

- Web interface: <http://127.0.0.1:8000/>
- API: <http://127.0.0.1:8000>
- Interactive Swagger documentation: <http://127.0.0.1:8000/docs>
- ReDoc documentation: <http://127.0.0.1:8000/redoc>

Running `python main.py` directly performs a PostgreSQL connection check.

Sign in using an existing account, or select **Create account**. The first registered account is an admin; later self-registered accounts receive the viewer role.

## API Endpoints

### Products

#### Create a product

```http
POST /products
Content-Type: application/json

{
  "sku": "SKU-001",
  "name": "Keyboard",
  "description": "Wireless keyboard",
  "purchase_price": 30.00,
  "selling_price": 49.99
}
```

`purchase_price` may be omitted when the cost is unknown. The legacy `price` field is accepted as an alias for `selling_price`.

#### List products

```http
GET /products?skip=0&limit=100&include_archived=false
```

Archived products are excluded by default. Set `include_archived=true` to include them.

#### Update or archive a product

```http
PATCH /products/1
Content-Type: application/json

{
  "description": "Wireless keyboard",
  "purchase_price": 30.00,
  "selling_price": 49.99
}
```

```http
POST /products/1/archive
GET /products/1/price-history
```

The existing `price` input and response field remain available as aliases for `selling_price`.

#### Categories

```http
POST /categories
GET /categories
```

Products can reference a category using `category_id`.

### Warehouses

```http
POST /warehouses
Content-Type: application/json

{
  "name": "Riga",
  "location": "Latvia"
}
```

```http
GET /warehouses?skip=0&limit=100
```

### Inventory

#### List inventory

```http
GET /inventory?skip=0&limit=100
```

The response includes `quantity_available`, calculated as:

```text
quantity_available = quantity_on_hand - quantity_reserved
```

#### Reserve inventory

```http
POST /inventory/reservations
Content-Type: application/json

{
  "product_id": 1,
  "warehouse_id": 1,
  "quantity": 3
}
```

The reservation quantity must be greater than zero. The endpoint returns:

- `200 OK` when the reservation succeeds
- `404 Not Found` when no matching inventory record exists
- `409 Conflict` when there is insufficient available stock

## Running Tests

```bash
pytest
```

The tests use an isolated SQLite database and do not require the PostgreSQL container.

## Stopping the Database

```bash
docker compose down
```

To remove the PostgreSQL data volume as well:

```bash
docker compose down -v
```
