import math
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.commerce_models import (
    Restaurant,
    Dish,
    Cart,
    CartItem,
    Order,
    OrderItem,
    OrderConfirmation,
)


CONFIRMATION_TTL_MINUTES = 10
STATUS_SEQUENCE = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]


def utc_now():
    return datetime.now(timezone.utc)


def as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def normalize_allergen(value):
    return str(value).strip().lower().replace("-", "_").replace(" ", "_")


def _dish_matches_diet(dish: Dish, diet: str) -> bool:
    diet = (diet or "veg").lower()
    veg_type = (dish.veg_type or "").lower()

    if diet == "veg":
        return veg_type == "veg"
    if diet == "jain":
        return veg_type == "veg" and dish.jain_friendly
    if diet == "eggetarian":
        return veg_type in {"veg", "egg"}
    if diet == "nonveg":
        return veg_type in {"veg", "egg", "nonveg"}
    return veg_type == "veg"


def dish_matches_profile(
    dish: Dish,
    user: User,
    requested_diet: str | None = None,
):
    if not _dish_matches_diet(dish, user.diet or "veg"):
        return False
    if requested_diet and not _dish_matches_diet(dish, requested_diet):
        return False

    user_allergens = {
        normalize_allergen(item)
        for item in (user.allergens or [])
        if normalize_allergen(item)
    }
    dish_allergens = {
        normalize_allergen(item)
        for item in (dish.allergens or [])
        if normalize_allergen(item)
    }

    return not (user_allergens & dish_allergens)


def haversine_km(latitude1, longitude1, latitude2, longitude2):
    radius_km = 6371.0
    lat1 = math.radians(float(latitude1))
    lon1 = math.radians(float(longitude1))
    lat2 = math.radians(float(latitude2))
    lon2 = math.radians(float(longitude2))
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )
    return 2 * radius_km * math.asin(min(1, math.sqrt(haversine)))


def calculate_eta(
    restaurant: Restaurant,
    prep_minutes: int,
    delivery_latitude=None,
    delivery_longitude=None,
):
    travel_minutes = 0
    if (
        delivery_latitude is not None
        and delivery_longitude is not None
        and restaurant.latitude is not None
        and restaurant.longitude is not None
    ):
        distance_km = haversine_km(
            restaurant.latitude,
            restaurant.longitude,
            delivery_latitude,
            delivery_longitude,
        )
        travel_minutes = math.ceil(distance_km / 30.0 * 60.0)

    return int(prep_minutes) + travel_minutes


def get_or_create_cart(db: Session, user: User):
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


def _effective_budget(user: User, requested_budget: int | None) -> int | None:
    saved_budget = user.budget
    if saved_budget is None:
        return requested_budget
    if requested_budget is None:
        return saved_budget
    return min(saved_budget, requested_budget)


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    user: User | None = None,
    budget: int | None = None,
):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found.")

    dishes = db.scalars(
        select(Dish)
        .where(Dish.restaurant_id == restaurant_id)
        .order_by(Dish.price, Dish.id)
    ).all()
    if user is not None:
        effective_budget = _effective_budget(user, budget)
        dishes = [
            dish
            for dish in dishes
            if dish_matches_profile(dish, user)
            and (
                effective_budget is None
                or dish.price <= effective_budget
            )
        ]
    return restaurant, dishes


def validate_dish_for_user(db: Session, dish_id: str, user: User):
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dish not found.",
        )

    if not dish_matches_profile(dish, user):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dish conflicts with your diet or allergen profile.",
        )

    return dish


def add_dish_to_cart(db: Session, user: User, dish_id: str, quantity: int):
    if quantity < 1 or quantity > 20:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quantity must be between 1 and 20.",
        )

    dish = validate_dish_for_user(db, dish_id, user)
    cart = get_or_create_cart(db, user)
    item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish.id,
        )
    )
    if item is None:
        item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=quantity,
        )
        db.add(item)
    else:
        item.quantity = min(item.quantity + quantity, 20)

    db.commit()
    db.refresh(cart)
    return cart


def remove_dish_from_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int | None = None,
):
    if quantity is not None and (quantity < 1 or quantity > 20):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quantity must be between 1 and 20.",
        )

    cart = get_or_create_cart(db, user)
    item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found.")

    if quantity is None:
        db.delete(item)
    else:
        item.quantity -= quantity
        if item.quantity <= 0:
            db.delete(item)

    db.commit()
    db.refresh(cart)
    return cart


def get_user_cart(db: Session, user: User):
    cart = get_or_create_cart(db, user)
    db.commit()
    return cart


def get_cart_items(db: Session, cart: Cart):
    return db.scalars(
        select(CartItem)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.id)
    ).all()


def cart_contents(db: Session, cart: Cart):
    items = []
    total = 0
    for cart_item in get_cart_items(db, cart):
        dish = db.get(Dish, cart_item.dish_id)
        if dish is None:
            continue
        line_total = dish.price * cart_item.quantity
        total += line_total
        items.append({
            "dish": dish,
            "quantity": cart_item.quantity,
            "line_total": line_total,
        })
    return {"items": items, "total": total}


def cart_snapshot(db: Session, cart: Cart):
    items = []
    total = 0

    for cart_item in get_cart_items(db, cart):
        dish = db.get(Dish, cart_item.dish_id)
        if dish is None:
            continue

        line_total = dish.price * cart_item.quantity
        total += line_total
        items.append({
            "dish_id": dish.id,
            "name": dish.name,
            "quantity": cart_item.quantity,
            "unit_price": dish.price,
            "line_total": line_total,
        })

    return items, total


def search_restaurants(
    db: Session,
    user: User,
    city=None,
    cuisine=None,
    rating=None,
    available=None,
    diet=None,
    budget=None,
    max_eta=None,
    latitude=None,
    longitude=None,
):
    statement = select(Restaurant)
    if city:
        statement = statement.where(Restaurant.city.ilike(city))
    if cuisine:
        statement = statement.where(Restaurant.cuisine.ilike(cuisine))
    if rating is not None:
        statement = statement.where(Restaurant.rating >= rating)
    if available is not None:
        statement = statement.where(Restaurant.is_open == available)

    restaurants = db.scalars(statement.order_by(Restaurant.rating.desc(), Restaurant.id)).all()
    effective_budget = _effective_budget(user, budget)
    effective_latitude = latitude if latitude is not None else user.latitude
    effective_longitude = longitude if longitude is not None else user.longitude

    results = []
    for restaurant in restaurants:
        dishes = db.scalars(
            select(Dish).where(Dish.restaurant_id == restaurant.id)
        ).all()

        compatible = [
            dish for dish in dishes
            if dish_matches_profile(dish, user, requested_diet=diet)
            and (
                effective_budget is None
                or dish.price <= effective_budget
            )
        ]
        if not compatible:
            continue

        prep_minutes = min(dish.prep_minutes for dish in compatible)
        eta_minutes = calculate_eta(
            restaurant,
            prep_minutes,
            effective_latitude,
            effective_longitude,
        )

        if max_eta is not None and eta_minutes > max_eta:
            continue

        results.append({
            "restaurant": restaurant,
            "eta_minutes": eta_minutes,
        })

    return results


def preview_order(db: Session, user: User):
    cart = get_or_create_cart(db, user)
    items, total = cart_snapshot(db, cart)

    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart is empty.",
        )

    restaurant_ids = set()
    max_prep = 0
    for item in items:
        dish = db.get(Dish, item["dish_id"])
        if dish is None:
            raise HTTPException(status_code=404, detail="Dish not found.")
        if not dish_matches_profile(dish, user):
            raise HTTPException(
                status_code=400,
                detail="Cart conflicts with your diet or allergen profile.",
            )

        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant is None:
            raise HTTPException(status_code=404, detail="Restaurant not found.")
        if not restaurant.is_open:
            raise HTTPException(
                status_code=400,
                detail=f"Restaurant {restaurant.id} is closed.",
            )

        restaurant_ids.add(restaurant.id)
        max_prep = max(max_prep, dish.prep_minutes)

    if not user.delivery_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A delivery address is required before previewing an order.",
        )

    eta_values = []
    for restaurant_id in restaurant_ids:
        restaurant = db.get(Restaurant, restaurant_id)
        restaurant_prep = max(
            dish.prep_minutes
            for item in items
            if (dish := db.get(Dish, item["dish_id"])) is not None
            and dish.restaurant_id == restaurant_id
        )
        eta_values.append(
            calculate_eta(
                restaurant,
                restaurant_prep,
                user.latitude,
                user.longitude,
            )
        )

    eta_minutes = max(eta_values)
    delivery_snapshot = {
        "delivery_address": user.delivery_address,
        "latitude": user.latitude,
        "longitude": user.longitude,
    }

    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_snapshot={
            "items": items,
            "total": total,
            "eta_minutes": eta_minutes,
            **delivery_snapshot,
        },
        total=total,
        expires_at=utc_now() + timedelta(minutes=CONFIRMATION_TTL_MINUTES),
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return confirmation, items, eta_minutes


def issue_additional_confirmation(
    db: Session,
    user: User,
    confirmation_id: uuid.UUID,
    acknowledged_total: int,
):
    confirmation = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id)
        .with_for_update()
    )
    if confirmation is None or confirmation.user_id != user.id:
        raise HTTPException(status_code=404, detail="Confirmation not found.")
    if confirmation.consumed_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Confirmation has already been consumed.",
        )
    if as_utc(confirmation.expires_at) <= utc_now():
        raise HTTPException(
            status_code=400,
            detail="Confirmation has expired.",
        )
    if confirmation.total <= 2000:
        raise HTTPException(
            status_code=400,
            detail="Additional confirmation is only required above 2000.",
        )
    if acknowledged_total != confirmation.total:
        raise HTTPException(
            status_code=400,
            detail="Acknowledged total does not match the order preview.",
        )

    snapshot = confirmation.cart_snapshot or {}
    cart = get_or_create_cart(db, user)
    current_items, current_total = cart_snapshot(db, cart)
    if (
        snapshot.get("items") != current_items
        or snapshot.get("total") != current_total
        or current_total != confirmation.total
        or snapshot.get("delivery_address") != user.delivery_address
        or snapshot.get("latitude") != user.latitude
        or snapshot.get("longitude") != user.longitude
    ):
        raise HTTPException(
            status_code=409,
            detail="Order details changed after preview. Preview again.",
        )

    for item in current_items:
        dish = validate_dish_for_user(db, item["dish_id"], user)
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant is None:
            raise HTTPException(status_code=404, detail="Restaurant not found.")
        if not restaurant.is_open:
            raise HTTPException(
                status_code=400,
                detail=f"Restaurant {restaurant.id} is closed.",
            )

    existing_id = snapshot.get("additional_confirmation_id")
    if existing_id:
        additional = db.get(OrderConfirmation, uuid.UUID(existing_id))
        if (
            additional is not None
            and additional.user_id == user.id
            and additional.consumed_at is None
            and as_utc(additional.expires_at) > utc_now()
        ):
            db.commit()
            return additional
        raise HTTPException(
            status_code=409,
            detail="An additional confirmation was already issued.",
        )

    additional = OrderConfirmation(
        user_id=user.id,
        cart_snapshot={
            "kind": "additional_confirmation",
            "preview_confirmation_id": str(confirmation.id),
            "items": current_items,
            "total": current_total,
            "eta_minutes": snapshot["eta_minutes"],
            "delivery_address": user.delivery_address,
            "latitude": user.latitude,
            "longitude": user.longitude,
        },
        total=current_total,
        expires_at=confirmation.expires_at,
    )
    db.add(additional)
    db.flush()
    confirmation.cart_snapshot = {
        **snapshot,
        "additional_confirmation_id": str(additional.id),
    }
    db.commit()
    db.refresh(additional)
    return additional


def place_order(
    db: Session,
    user: User,
    confirmation_id: uuid.UUID,
    additional_confirmation_id: uuid.UUID | None,
):
    confirmation = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id)
        .with_for_update()
    )
    if (
        confirmation is None
        or confirmation.user_id != user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Confirmation not found.",
        )

    if confirmation.consumed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmation has already been consumed.",
        )

    if as_utc(confirmation.expires_at) <= utc_now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation has expired.",
        )

    cart = get_or_create_cart(db, user)
    current_items, current_total = cart_snapshot(db, cart)
    snapshot = confirmation.cart_snapshot or {}

    if (
        snapshot.get("items") != current_items
        or snapshot.get("total") != current_total
        or confirmation.total != current_total
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cart changed after preview. Preview the order again.",
        )

    if snapshot.get("delivery_address") != user.delivery_address:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Delivery address changed after preview. Preview the order again.",
        )
    if snapshot.get("latitude") != user.latitude:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Delivery coordinates changed after preview. Preview the order again.",
        )
    if snapshot.get("longitude") != user.longitude:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Delivery coordinates changed after preview. Preview the order again.",
        )

    if current_total > 2000:
        if additional_confirmation_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An additional confirmation is required.",
            )

        additional = db.scalar(
            select(OrderConfirmation)
            .where(OrderConfirmation.id == additional_confirmation_id)
            .with_for_update()
        )
        if additional is None or additional.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Additional confirmation not found.",
            )
        if additional.consumed_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Additional confirmation has already been consumed.",
            )
        if as_utc(additional.expires_at) <= utc_now():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Additional confirmation has expired.",
            )

        additional_snapshot = additional.cart_snapshot or {}
        if (
            additional_snapshot.get("kind") != "additional_confirmation"
            or additional_snapshot.get("preview_confirmation_id")
            != str(confirmation_id)
            or additional_snapshot.get("items") != current_items
            or additional_snapshot.get("total") != current_total
            or additional.total != current_total
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Additional confirmation does not match this preview.",
            )
        if (
            additional_snapshot.get("delivery_address")
            != user.delivery_address
            or additional_snapshot.get("latitude") != user.latitude
            or additional_snapshot.get("longitude") != user.longitude
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Delivery details changed after additional confirmation.",
            )

    for item in current_items:
        dish = validate_dish_for_user(db, item["dish_id"], user)
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant is None:
            raise HTTPException(status_code=404, detail="Restaurant not found.")
        if not restaurant.is_open:
            raise HTTPException(
                status_code=400,
                detail=f"Restaurant {restaurant.id} is closed.",
            )

    if not user.delivery_address:
        raise HTTPException(
            status_code=400,
            detail="A delivery address is required.",
        )

    order = Order(
        user_id=user.id,
        status="PLACED",
        total=current_total,
        delivery_address=user.delivery_address,
        eta_minutes=int(snapshot["eta_minutes"]),
    )
    db.add(order)
    db.flush()

    for item in current_items:
        db.add(OrderItem(
            order_id=order.id,
            dish_id=item["dish_id"],
            dish_name=item["name"],
            quantity=item["quantity"],
            unit_price=item["unit_price"],
        ))

    for cart_item in get_cart_items(db, cart):
        db.delete(cart_item)

    confirmation.consumed_at = utc_now()
    if current_total > 2000:
        additional.consumed_at = utc_now()
    db.commit()
    db.refresh(order)
    return order


def get_owned_order(db: Session, user: User, order_id: uuid.UUID):
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )
    return order


def order_details(db: Session, order: Order):
    items = db.scalars(
        select(OrderItem).where(OrderItem.order_id == order.id)
    ).all()
    return {
        "id": order.id,
        "status": order.status,
        "total": order.total,
        "delivery_address": order.delivery_address,
        "eta_minutes": order.eta_minutes,
        "created_at": order.created_at,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.unit_price * item.quantity,
            }
            for item in items
        ],
    }


def advance_order_status(db: Session, user: User, order_id: uuid.UUID):
    order = get_owned_order(db, user, order_id)
    if order.status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cancelled orders cannot advance.")
    if order.status == "DELIVERED":
        return order

    try:
        index = STATUS_SEQUENCE.index(order.status)
    except ValueError:
        raise HTTPException(status_code=409, detail="Order has an unknown status.")

    if index + 1 < len(STATUS_SEQUENCE):
        order.status = STATUS_SEQUENCE[index + 1]
        db.commit()
        db.refresh(order)
    return order


def cancel_order(db: Session, user: User, order_id: uuid.UUID):
    order = get_owned_order(db, user, order_id)
    if order.status in {"OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order cannot be cancelled at this stage.",
        )

    order.status = "CANCELLED"
    db.commit()
    db.refresh(order)
    return order
