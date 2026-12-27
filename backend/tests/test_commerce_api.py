import os
from uuid import UUID, uuid4

import pytest


def test_restaurant_search_menu_and_cart_total(commerce_setup):
    client = commerce_setup["client"]

    search = client.get(
        "/api/restaurants",
        params={
            "city": "Bengaluru",
            "available": True,
            "budget": 500,
        },
    )
    assert search.status_code == 200
    assert any(item["id"] == "R001" for item in search.json())
    assert all(item["is_open"] for item in search.json())

    menu = client.get("/api/restaurants/R001/menu")
    assert menu.status_code == 200
    assert [dish["id"] for dish in menu.json()] == ["D0001"]

    added = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 2},
    )
    assert added.status_code == 200
    assert added.json()["total"] == 400
    assert added.json()["items"][0]["restaurant_name"] == "Open Test Restaurant"

    cart = client.get("/api/cart")
    assert cart.status_code == 200
    assert cart.json()["items"][0]["quantity"] == 2
    assert cart.json()["total"] == 400
    assert cart.json()["items"][0]["restaurant_name"] == "Open Test Restaurant"


def test_allergen_diet_and_closed_restaurant_enforcement(commerce_setup):
    client = commerce_setup["client"]

    peanut = client.post(
        "/api/cart/items",
        json={"dish_id": "D0002", "quantity": 1},
    )
    assert peanut.status_code == 400

    egg = client.post(
        "/api/cart/items",
        json={"dish_id": "D0003", "quantity": 1},
    )
    assert egg.status_code == 400

    closed = client.post(
        "/api/cart/items",
        json={"dish_id": "D0004", "quantity": 1},
    )
    assert closed.status_code == 200

    preview = client.post("/api/orders/preview")
    assert preview.status_code == 400
    assert "closed" in preview.json()["detail"].lower()


def test_user_isolation(commerce_setup):
    client = commerce_setup["client"]

    added = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
    )
    assert added.status_code == 200

    preview = client.post("/api/orders/preview")
    assert preview.status_code == 200
    assert preview.json()["delivery_fee"] == 0
    confirmation_id = preview.json()["confirmation_id"]

    placed = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert placed.status_code == 201
    order_id = placed.json()["id"]

    tracked = client.get(f"/api/orders/{order_id}")
    assert tracked.status_code == 200

    other_user = commerce_setup["other_user"]
    app_module = __import__("app.main", fromlist=["app"])
    app_module.app.dependency_overrides[
        __import__("app.core.dependencies", fromlist=["get_current_user"]).get_current_user
    ] = lambda: other_user

    isolated = client.get(f"/api/orders/{order_id}")
    assert isolated.status_code == 404


def test_preview_expired_invalid_and_reused_confirmation(commerce_setup):
    client = commerce_setup["client"]

    invalid = client.post(
        "/api/orders",
        json={"confirmation_id": str(uuid4())},
    )
    assert invalid.status_code == 404

    client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
    )
    preview = client.post("/api/orders/preview")
    assert preview.status_code == 200
    confirmation_id = preview.json()["confirmation_id"]

    placed = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert placed.status_code == 201

    reused = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert reused.status_code == 409


def test_expired_confirmation(commerce_setup):
    client = commerce_setup["client"]
    from uuid import UUID

    client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
    )
    preview = client.post("/api/orders/preview")
    confirmation_id = preview.json()["confirmation_id"]

    session = commerce_setup["session_factory"]()
    from app.db.commerce_models import OrderConfirmation
    from datetime import datetime, timezone, timedelta

    confirmation = session.get(
        OrderConfirmation,
        UUID(confirmation_id),
    )
    confirmation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()
    session.close()

    expired = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert expired.status_code == 400


def test_additional_confirmation_status_and_cancellation(commerce_setup):
    client = commerce_setup["client"]

    client.post(
        "/api/cart/items",
        json={"dish_id": "D0005", "quantity": 1},
    )
    preview = client.post("/api/orders/preview")
    assert preview.status_code == 200
    assert preview.json()["requires_additional_confirmation"] is True
    assert preview.json()["additional_confirmation_id"] is None

    confirmation_id = preview.json()["confirmation_id"]
    blocked = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert blocked.status_code == 400

    additional_confirmation = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": confirmation_id,
            "acknowledged_total": 2100,
        },
    )
    assert additional_confirmation.status_code == 200
    assert additional_confirmation.json()["total"] == 2100

    placed = client.post(
        "/api/orders",
        json={
            "confirmation_id": confirmation_id,
            "additional_confirmation_id": additional_confirmation.json()[
                "additional_confirmation_id"
            ],
        },
    )
    assert placed.status_code == 201
    order_id = placed.json()["id"]

    public_status_change = client.post(
        f"/api/orders/{order_id}/advance-status"
    )
    assert public_status_change.status_code == 404

    expected = [
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]

    from app.services.commerce_service import advance_order_status
    session = commerce_setup["session_factory"]()

    for status_value in expected:
        advanced = advance_order_status(
            session,
            commerce_setup["user"],
            UUID(order_id),
        )
        assert advanced.status == status_value

    session.close()

    cancelled = client.post(
        f"/api/orders/{order_id}/cancel"
    )
    assert cancelled.status_code == 409


def test_cancellation_before_delivery(commerce_setup):
    client = commerce_setup["client"]

    client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
    )
    preview = client.post("/api/orders/preview")
    placed = client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )
    assert placed.status_code == 201

    cancelled = client.post(
        f"/api/orders/{placed.json()['id']}/cancel"
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


def test_jain_and_eggetarian_profiles(commerce_setup):
    client = commerce_setup["client"]
    user = commerce_setup["user"]

    user.diet = "jain"
    jain_valid = client.post(
        "/api/cart/items",
        json={"dish_id": "D0005", "quantity": 1},
    )
    assert jain_valid.status_code == 200

    jain_invalid = client.post(
        "/api/cart/items",
        json={"dish_id": "D0003", "quantity": 1},
    )
    assert jain_invalid.status_code == 400

    removed = client.request(
        "DELETE",
        "/api/cart/items/D0005",
    )
    assert removed.status_code == 200
    assert removed.json()["total"] == 0

    user.diet = "eggetarian"
    egg_valid = client.post(
        "/api/cart/items",
        json={"dish_id": "D0003", "quantity": 1},
    )
    assert egg_valid.status_code == 200


def test_menu_filters_every_diet_and_always_excludes_profile_allergens(
    commerce_setup,
):
    client = commerce_setup["client"]
    user = commerce_setup["user"]
    user.budget = 3000
    user.allergens = []

    expected_by_diet = {
        "veg": {"D0001", "D0002", "D0005", "D0006"},
        "jain": {"D0001", "D0005", "D0006"},
        "eggetarian": {"D0001", "D0002", "D0003", "D0005", "D0006"},
        "nonveg": {"D0001", "D0002", "D0003", "D0005", "D0006"},
    }
    for diet, expected_ids in expected_by_diet.items():
        user.diet = diet
        menu = client.get("/api/restaurants/R001/menu")
        assert menu.status_code == 200
        assert {dish["id"] for dish in menu.json()} == expected_ids

    user.diet = "nonveg"
    user.allergens = ["PeaNut"]
    allergen_filtered = client.get("/api/restaurants/R001/menu")
    assert allergen_filtered.status_code == 200
    assert "D0002" not in {
        dish["id"] for dish in allergen_filtered.json()
    }


def test_search_cannot_relax_saved_diet_or_budget(commerce_setup):
    from app.services.commerce_service import get_restaurant_menu

    client = commerce_setup["client"]
    user = commerce_setup["user"]
    user.diet = "veg"
    user.allergens = ["peanut"]
    user.budget = 300

    search = client.get(
        "/api/restaurants",
        params={
            "city": "Bengaluru",
            "diet": "nonveg",
            "budget": 9999,
        },
    )
    assert search.status_code == 200

    for restaurant in search.json():
        _, dishes = get_restaurant_menu(
            commerce_setup["db"],
            restaurant["id"],
            user,
            budget=9999,
        )
        assert dishes
        assert all(dish.price <= 300 for dish in dishes)
        assert all(dish.veg_type == "veg" for dish in dishes)
        assert all(
            "peanut" not in (dish.allergens or [])
            for dish in dishes
        )


def test_order_thresholds_and_mismatched_additional_confirmation(commerce_setup):
    client = commerce_setup["client"]

    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
    below_preview = client.post("/api/orders/preview")
    assert below_preview.status_code == 200
    assert below_preview.json()["requires_additional_confirmation"] is False
    assert below_preview.json()["exceeds_budget"] is False
    assert below_preview.json()["additional_confirmation_id"] is None
    below_place = client.post(
        "/api/orders",
        json={
            "confirmation_id": below_preview.json()["confirmation_id"],
            "additional_confirmation_id": str(uuid4()),
        },
    )
    assert below_place.status_code == 201

    client.post("/api/cart/items", json={"dish_id": "D0006", "quantity": 1})
    exact_preview = client.post("/api/orders/preview")
    assert exact_preview.status_code == 200
    assert exact_preview.json()["total"] == 2000
    assert exact_preview.json()["requires_additional_confirmation"] is False
    assert exact_preview.json()["exceeds_budget"] is True

    exact_place = client.post(
        "/api/orders",
        json={"confirmation_id": exact_preview.json()["confirmation_id"]},
    )
    assert exact_place.status_code == 201

    client.post("/api/cart/items", json={"dish_id": "D0005", "quantity": 1})
    above_preview = client.post("/api/orders/preview")
    assert above_preview.status_code == 200
    assert above_preview.json()["requires_additional_confirmation"] is True
    assert above_preview.json()["exceeds_budget"] is True
    assert above_preview.json()["additional_confirmation_id"] is None

    wrong_acknowledgement = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": above_preview.json()["confirmation_id"],
            "acknowledged_total": 2101,
        },
    )
    assert wrong_acknowledgement.status_code == 400

    issued = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": above_preview.json()["confirmation_id"],
            "acknowledged_total": above_preview.json()["total"],
        },
    )
    assert issued.status_code == 200

    mismatched = client.post(
        "/api/orders",
        json={
            "confirmation_id": above_preview.json()["confirmation_id"],
            "additional_confirmation_id": str(uuid4()),
        },
    )
    assert mismatched.status_code == 404


def test_expired_reused_and_cross_user_additional_confirmation(commerce_setup):
    client = commerce_setup["client"]
    client.post("/api/cart/items", json={"dish_id": "D0005", "quantity": 1})
    preview = client.post("/api/orders/preview")

    confirmation_id = preview.json()["confirmation_id"]
    issued = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": confirmation_id,
            "acknowledged_total": preview.json()["total"],
        },
    )
    assert issued.status_code == 200
    additional_id = issued.json()["additional_confirmation_id"]
    placed = client.post(
        "/api/orders",
        json={
            "confirmation_id": confirmation_id,
            "additional_confirmation_id": additional_id,
        },
    )
    assert placed.status_code == 201

    reused = client.post(
        "/api/orders",
        json={
            "confirmation_id": confirmation_id,
            "additional_confirmation_id": additional_id,
        },
    )
    assert reused.status_code == 409

    client.post("/api/cart/items", json={"dish_id": "D0005", "quantity": 1})
    expired_preview = client.post("/api/orders/preview")
    expired_confirmation_id = expired_preview.json()["confirmation_id"]
    expired_issued = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": expired_confirmation_id,
            "acknowledged_total": expired_preview.json()["total"],
        },
    )
    assert expired_issued.status_code == 200
    expired_additional_id = expired_issued.json()["additional_confirmation_id"]

    session = commerce_setup["session_factory"]()
    from app.db.commerce_models import OrderConfirmation
    from datetime import datetime, timedelta, timezone
    from uuid import UUID

    additional = session.get(
        OrderConfirmation,
        UUID(expired_additional_id),
    )
    additional.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.commit()
    session.close()

    expired = client.post(
        "/api/orders",
        json={
            "confirmation_id": expired_confirmation_id,
            "additional_confirmation_id": expired_additional_id,
        },
    )
    assert expired.status_code == 400


def test_delivery_and_cart_snapshot_changes_after_preview(commerce_setup):
    client = commerce_setup["client"]

    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
    preview = client.post("/api/orders/preview")
    confirmation_id = preview.json()["confirmation_id"]

    commerce_setup["user"].delivery_address = "Changed address"
    address_change = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert address_change.status_code == 409

    commerce_setup["user"].delivery_address = "Test address"
    commerce_setup["user"].latitude = 13.0000
    coordinate_change = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert coordinate_change.status_code == 409

    commerce_setup["user"].latitude = 12.9716
    commerce_setup["user"].longitude = 78.0000
    longitude_change = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert longitude_change.status_code == 409

    commerce_setup["user"].longitude = 77.5946
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
    cart_change = client.post(
        "/api/orders",
        json={"confirmation_id": confirmation_id},
    )
    assert cart_change.status_code == 400 or cart_change.status_code == 409


def test_cross_user_confirmation_and_order_access(commerce_setup):
    client = commerce_setup["client"]

    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
    preview = client.post("/api/orders/preview")
    placed = client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )
    assert placed.status_code == 201

    app_module = __import__("app.main", fromlist=["app"])
    dependencies_module = __import__(
        "app.core.dependencies",
        fromlist=["get_current_user"],
    )
    app_module.app.dependency_overrides[
        dependencies_module.get_current_user
    ] = lambda: commerce_setup["other_user"]

    foreign_confirmation = client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )
    assert foreign_confirmation.status_code == 404

    foreign_order = client.get(f"/api/orders/{placed.json()['id']}")
    assert foreign_order.status_code == 404

    foreign_cancel = client.post(
        f"/api/orders/{placed.json()['id']}/cancel"
    )
    assert foreign_cancel.status_code == 404


def test_high_value_confirmation_requires_explicit_same_user_ack(commerce_setup):
    client = commerce_setup["client"]
    client.post("/api/cart/items", json={"dish_id": "D0005", "quantity": 1})
    preview = client.post("/api/orders/preview")
    assert preview.status_code == 200
    assert preview.json()["additional_confirmation_id"] is None
    primary_confirmation_id = preview.json()["confirmation_id"]

    issued = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": primary_confirmation_id,
            "acknowledged_total": preview.json()["total"],
        },
    )
    assert issued.status_code == 200
    additional_confirmation_id = issued.json()["additional_confirmation_id"]

    app_module = __import__("app.main", fromlist=["app"])
    dependencies_module = __import__(
        "app.core.dependencies",
        fromlist=["get_current_user"],
    )
    app_module.app.dependency_overrides[
        dependencies_module.get_current_user
    ] = lambda: commerce_setup["other_user"]

    foreign_ack = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": primary_confirmation_id,
            "acknowledged_total": preview.json()["total"],
        },
    )
    assert foreign_ack.status_code == 404

    foreign_placement = client.post(
        "/api/orders",
        json={
            "confirmation_id": primary_confirmation_id,
            "additional_confirmation_id": additional_confirmation_id,
        },
    )
    assert foreign_placement.status_code == 404


def test_concurrent_confirmation_replay(commerce_setup):
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.skip(
            "PostgreSQL TEST_DATABASE_URL not configured; "
            "SQLite does not provide row-lock concurrency semantics."
        )

    from concurrent.futures import ThreadPoolExecutor

    client = commerce_setup["client"]
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
    preview = client.post("/api/orders/preview")
    confirmation_id = preview.json()["confirmation_id"]

    def replay():
        session = commerce_setup["session_factory"]()
        try:
            from app.services.commerce_service import place_order
            order = place_order(
                session,
                commerce_setup["user"],
                UUID(confirmation_id),
                None,
            )
            return ("placed", order.id)
        except Exception as error:
            session.rollback()
            return ("rejected", getattr(error, "status_code", 409))
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: replay(), range(2)))

    assert sum(result[0] == "placed" for result in results) == 1
    assert sum(result[0] == "rejected" for result in results) == 1


def test_order_commit_failure_rolls_back_state(commerce_setup):
    from app.db.commerce_models import (
        Cart,
        CartItem,
        Order,
        OrderConfirmation,
    )
    from app.services.commerce_service import place_order

    client = commerce_setup["client"]
    session_factory = commerce_setup["session_factory"]

    client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
    )
    preview = client.post("/api/orders/preview")
    assert preview.status_code == 200
    confirmation_id = UUID(preview.json()["confirmation_id"])

    order_session = session_factory()

    def fail_commit():
        raise RuntimeError("simulated order transaction commit failure")

    order_session.commit = fail_commit
    with pytest.raises(RuntimeError, match="simulated order transaction"):
        place_order(
            order_session,
            commerce_setup["user"],
            confirmation_id,
            None,
        )
    order_session.rollback()
    order_session.close()

    verify_session = session_factory()
    try:
        cart = verify_session.query(Cart).filter_by(
            user_id=commerce_setup["user"].id
        ).one()
        cart_items = verify_session.query(CartItem).filter_by(
            cart_id=cart.id
        ).all()
        confirmation = verify_session.get(
            OrderConfirmation,
            confirmation_id,
        )

        assert verify_session.query(Order).filter_by(
            user_id=commerce_setup["user"].id
        ).count() == 0
        assert len(cart_items) == 1
        assert confirmation.consumed_at is None
    finally:
        verify_session.close()
