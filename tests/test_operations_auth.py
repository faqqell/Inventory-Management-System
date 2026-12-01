def auth_headers(client, username="admin", password="password123"):
    register = client.post(
        "/auth/register",
        json={"username": username, "password": password, "role": "admin"},
    )
    assert register.status_code == 200
    token = register.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_customer_purchase_order_and_stock_flow(client):
    headers = auth_headers(client)

    customer = client.post(
        "/customers",
        json={"name": "Example Customer", "email": "customer@example.com"},
        headers=headers,
    )
    assert customer.status_code == 201

    purchase = client.post(
        "/purchases",
        headers={**headers, "Idempotency-Key": "purchase-1"},
        json={
            "warehouse_id": 1,
            "supplier": "Example Supplier",
            "items": [{"product_id": 1, "quantity": 3, "unit_cost": "6.00"}],
        },
    )
    assert purchase.status_code == 201
    purchase_id = purchase.json()["id"]
    repeated = client.post(
        "/purchases",
        headers={**headers, "Idempotency-Key": "purchase-1"},
        json={
            "warehouse_id": 1,
            "supplier": "Example Supplier",
            "items": [{"product_id": 1, "quantity": 3, "unit_cost": "6.00"}],
        },
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == purchase_id

    order = client.post(
        "/orders",
        headers={**headers, "Idempotency-Key": "order-1"},
        json={
            "customer_id": customer.json()["id"],
            "warehouse_id": 1,
            "items": [{"product_id": 1, "quantity": 2, "unit_price": "10.00"}],
        },
    )
    assert order.status_code == 201
    inventory = client.get("/inventory").json()[0]
    assert inventory["quantity_on_hand"] == 6


def test_rbac_rejects_viewer_mutation(client):
    headers = auth_headers(client)
    viewer = client.post(
        "/users",
        headers=headers,
        json={"username": "viewer", "password": "password123", "role": "viewer"},
    )
    assert viewer.status_code == 201

    login = client.post(
        "/auth/login",
        json={"username": "viewer", "password": "password123"},
    )
    assert login.status_code == 200
    viewer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.post(
        "/customers",
        headers=viewer_headers,
        json={"name": "Blocked Customer"},
    )
    assert response.status_code == 403


def test_stock_transfer_moves_quantity(client):
    headers = auth_headers(client)
    destination = client.post(
        "/warehouses",
        headers=headers,
        json={"name": "Destination", "location": "Riga"},
    )
    assert destination.status_code == 201

    transfer = client.post(
        "/stock/transfers",
        headers={**headers, "Idempotency-Key": "transfer-1"},
        json={
            "product_id": 1,
            "source_warehouse_id": 1,
            "destination_warehouse_id": destination.json()["id"],
            "quantity": 2,
        },
    )
    assert transfer.status_code == 201
    inventory = {row["warehouse_id"]: row for row in client.get("/inventory").json()}
    assert inventory[1]["quantity_on_hand"] == 3
    assert inventory[destination.json()["id"]]["quantity_on_hand"] == 2
