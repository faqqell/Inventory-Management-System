def test_product_category_prices_and_price_history(client):
    category_response = client.post(
        "/categories",
        json={"name": "Accessories", "description": "Computer accessories"},
    )
    assert category_response.status_code == 201
    category_id = category_response.json()["id"]

    product_response = client.post(
        "/products",
        json={
            "sku": "SKU-2",
            "name": "Mouse",
            "description": "Wireless mouse",
            "category_id": category_id,
            "purchase_price": "12.50",
            "selling_price": "25.00",
        },
    )
    assert product_response.status_code == 201
    product = product_response.json()
    assert product["price"] == product["selling_price"] == 25.0
    assert product["purchase_price"] == 12.5

    initial_history = client.get(f"/products/{product['id']}/price-history")
    assert initial_history.status_code == 200
    assert len(initial_history.json()) == 1

    description_update = client.patch(
        f"/products/{product['id']}",
        json={"description": "Bluetooth wireless mouse"},
    )
    assert description_update.status_code == 200
    assert len(client.get(f"/products/{product['id']}/price-history").json()) == 1

    update_response = client.patch(
        f"/products/{product['id']}",
        json={"purchase_price": "14.00", "selling_price": "28.00"},
    )
    assert update_response.status_code == 200
    history = client.get(f"/products/{product['id']}/price-history").json()
    assert len(history) == 2
    assert history[-1]["purchase_price_old"] == 12.5
    assert history[-1]["purchase_price_new"] == 14.0
    assert history[-1]["selling_price_old"] == 25.0
    assert history[-1]["selling_price_new"] == 28.0

    archive_response = client.post(f"/products/{product['id']}/archive")
    assert archive_response.status_code == 200
    assert archive_response.json()["is_active"] is False
    assert all(item["id"] != product["id"] for item in client.get("/products").json())
    archived = client.get("/products?include_archived=true").json()
    assert any(item["id"] == product["id"] for item in archived)


def test_product_accepts_legacy_price_input(client):
    response = client.post(
        "/products",
        json={"sku": "SKU-3", "name": "Legacy client", "price": 15.0},
    )

    assert response.status_code == 201
    assert response.json()["selling_price"] == response.json()["price"] == 15.0


def test_warehouse_endpoints_create_and_list_warehouses(client):
    create_response = client.post(
        "/warehouses",
        json={"name": "Secondary warehouse", "location": "Riga"},
    )

    assert create_response.status_code == 201
    assert create_response.json()["location"] == "Riga"

    list_response = client.get("/warehouses")
    assert list_response.status_code == 200
    assert [warehouse["name"] for warehouse in list_response.json()] == [
        "Test warehouse",
        "Secondary warehouse",
    ]
