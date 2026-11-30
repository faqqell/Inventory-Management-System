from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import pytest

from database import Base
from models.inventory import Inventory


def test_inventory_reports_available_quantity(client):
    response = client.get("/inventory")

    assert response.status_code == 200
    assert response.json()[0]["quantity_available"] == 4


def test_reservation_updates_reserved_and_available_quantities(client):
    response = client.post(
        "/inventory/reservations",
        json={"product_id": 1, "warehouse_id": 1, "quantity": 3},
    )

    assert response.status_code == 200
    assert response.json()["quantity_reserved"] == 4
    assert response.json()["quantity_available"] == 1


def test_reservation_rejects_insufficient_stock_without_changing_inventory(client):
    response = client.post(
        "/inventory/reservations",
        json={"product_id": 1, "warehouse_id": 1, "quantity": 5},
    )

    assert response.status_code == 409
    inventory = client.get("/inventory").json()[0]
    assert inventory["quantity_reserved"] == 1
    assert inventory["quantity_available"] == 4


@pytest.mark.parametrize(
    ("quantity_on_hand", "quantity_reserved"),
    [(-1, 0), (1, -1), (1, 2)],
)
def test_inventory_constraints_reject_invalid_quantities(
    quantity_on_hand, quantity_reserved
):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)

    with TestingSession() as db:
        db.add(
            Inventory(
                product_id=1,
                warehouse_id=1,
                quantity_on_hand=quantity_on_hand,
                quantity_reserved=quantity_reserved,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
