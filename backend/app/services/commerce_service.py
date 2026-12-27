import logging
import math
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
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
DISH_SEARCH_BATCH_SIZE = 500
STATUS_SEQUENCE = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]
logger = logging.getLogger(__name__)
_CONFIRMATION_LOCKS_GUARD = threading.Lock()
_CONFIRMATION_LOCKS: dict[uuid.UUID, threading.Lock] = {}


@contextmanager
def _confirmation_lock(confirmation_id: uuid.UUID):
    with _CONFIRMATION_LOCKS_GUARD:
        lock = _CONFIRMATION_LOCKS.setdefault(
            confirmation_id,
            threading.Lock(),
        )
    lock.acquire()
    try:
        yield
    finally:
        lock.release()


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
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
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
    rows = db.execute(
        select(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .outerjoin(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.id)
    ).all()
    for cart_item, dish, restaurant in rows:
        line_total = dish.price * cart_item.quantity
        total += line_total
        items.append({
            "dish": dish,
            "restaurant": restaurant,
            "quantity": cart_item.quantity,
            "line_total": line_total,
        })
    return {"items": items, "total": total}


def cart_snapshot(db: Session, cart: Cart):
    items = []
    total = 0
    rows = db.execute(
        select(CartItem, Dish)
        .join(Dish, CartItem.dish_id == Dish.id)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.id)
        .execution_options(populate_existing=True)
    ).all()

    for cart_item, dish in rows:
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


CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "banglore": "Bengaluru",
    "bengalooru": "Bengaluru",
    "blr": "Bengaluru",
    "bombay": "Mumbai",
    "bom": "Mumbai",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "madras": "Chennai",
    "poona": "Pune",
    "hyd": "Hyderabad",
}


def normalize_city_name(city: str | None) -> str | None:
    if not city:
        return None
    cleaned = " ".join(city.strip().split())
    if not cleaned:
        return None
    return CITY_ALIASES.get(cleaned.lower(), cleaned)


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
    normalized_city = normalize_city_name(city)
    if normalized_city:
        statement = statement.where(Restaurant.city.ilike(normalized_city))
    if cuisine and cuisine.strip():
        statement = statement.where(
            Restaurant.cuisine.ilike(f"%{cuisine.strip()}%")
        )
    if rating is not None:
        statement = statement.where(Restaurant.rating >= rating)
    if available is not None:
        statement = statement.where(Restaurant.is_open == available)

    restaurant_query_started_at = time.perf_counter()
    restaurants = db.scalars(
        statement.order_by(Restaurant.rating.desc(), Restaurant.id)
    ).all()
    logger.info(
        "agent_timing stage=restaurant_search_candidates_db "
        "duration_ms=%.1f restaurants=%d",
        (time.perf_counter() - restaurant_query_started_at) * 1000,
        len(restaurants),
    )

    effective_budget = _effective_budget(user, budget)
    effective_latitude = latitude if latitude is not None else user.latitude
    effective_longitude = longitude if longitude is not None else user.longitude

    restaurant_ids = [restaurant.id for restaurant in restaurants]
    if not restaurant_ids:
        return []

    user_allergens = {
        normalize_allergen(item)
        for item in (user.allergens or [])
        if normalize_allergen(item)
    }
    user_diet = (user.diet or "veg").lower()
    requested_diet_lower = (diet or "").lower() or None

    compatible_prep_by_restaurant: dict[str, int] = {}
    scanned_dishes = 0
    dish_scan_started_at = time.perf_counter()

    for batch_start in range(
        0,
        len(restaurant_ids),
        DISH_SEARCH_BATCH_SIZE,
    ):
        restaurant_batch = restaurant_ids[
            batch_start:batch_start + DISH_SEARCH_BATCH_SIZE
        ]
        dish_stmt = select(
            Dish.restaurant_id,
            Dish.prep_minutes,
            Dish.allergens,
            Dish.veg_type,
            Dish.jain_friendly,
        ).where(
            Dish.restaurant_id.in_(restaurant_batch)
        )

        if effective_budget is not None:
            dish_stmt = dish_stmt.where(Dish.price <= effective_budget)

        if user_diet == "jain" or requested_diet_lower == "jain":
            dish_stmt = dish_stmt.where(
                func.lower(Dish.veg_type) == "veg",
                Dish.jain_friendly.is_(True),
            )
        elif user_diet == "veg" or requested_diet_lower == "veg":
            dish_stmt = dish_stmt.where(
                func.lower(Dish.veg_type) == "veg"
            )
        elif user_diet == "eggetarian" or requested_diet_lower == "eggetarian":
            dish_stmt = dish_stmt.where(
                func.lower(Dish.veg_type).in_(["veg", "egg"])
            )

        dishes = db.execute(dish_stmt).yield_per(DISH_SEARCH_BATCH_SIZE)

        for restaurant_id, prep_minutes, allergens, veg_type, jain_friendly in dishes:
            scanned_dishes += 1
            veg_lower = (veg_type or "").lower()
            if user_diet == "nonveg" and veg_lower not in {"veg", "egg", "nonveg"}:
                continue
            if requested_diet_lower == "nonveg" and veg_lower not in {"veg", "egg", "nonveg"}:
                continue
            if user_allergens:
                dish_allergens = {
                    normalize_allergen(item)
                    for item in (allergens or [])
                    if normalize_allergen(item)
                }
                if user_allergens & dish_allergens:
                    continue

            current_prep = compatible_prep_by_restaurant.get(restaurant_id)
            if current_prep is None or prep_minutes < current_prep:
                compatible_prep_by_restaurant[restaurant_id] = prep_minutes

    logger.info(
        "agent_timing stage=restaurant_search_dishes_db "
        "duration_ms=%.1f dishes=%d matches=%d",
        (time.perf_counter() - dish_scan_started_at) * 1000,
        scanned_dishes,
        len(compatible_prep_by_restaurant),
    )

    results = []
    for restaurant in restaurants:
        prep_minutes = compatible_prep_by_restaurant.get(
            restaurant.id
        )
        if prep_minutes is None:
            continue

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


def _validate_checkout_state(db: Session, user: User):
    """Run all Step 1/Step 2 server-side commerce and safety validations."""
    cart = get_or_create_cart(db, user)
    rows = db.execute(
        select(CartItem, Dish, Restaurant)
        .outerjoin(Dish, CartItem.dish_id == Dish.id)
        .outerjoin(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.id)
        .execution_options(populate_existing=True)
    ).all()

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart is empty.",
        )

    items = []
    total = 0
    restaurants_by_id: dict[str, Restaurant] = {}
    prep_by_restaurant: dict[str, int] = {}

    for cart_item, dish, restaurant in rows:
        if cart_item.quantity < 1 or cart_item.quantity > 20:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cart item quantity must be between 1 and 20.",
            )
        if dish is None:
            raise HTTPException(status_code=404, detail="Dish not found.")
        if restaurant is None:
            raise HTTPException(status_code=404, detail="Restaurant not found.")
        if not restaurant.is_open:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Restaurant {restaurant.name} ({restaurant.id}) is closed.",
            )
        if not dish_matches_profile(dish, user):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Dish {dish.name} conflicts with your diet or allergen profile.",
            )

        line_total = dish.price * cart_item.quantity
        total += line_total
        items.append({
            "dish_id": dish.id,
            "name": dish.name,
            "quantity": cart_item.quantity,
            "unit_price": dish.price,
            "line_total": line_total,
        })
        restaurants_by_id[restaurant.id] = restaurant
        current_prep = prep_by_restaurant.get(restaurant.id, 0)
        if dish.prep_minutes > current_prep:
            prep_by_restaurant[restaurant.id] = dish.prep_minutes

    if not user.delivery_address or not user.delivery_address.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A delivery address is required before previewing an order.",
        )

    if user.latitude is not None and not (-90 <= user.latitude <= 90):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivery latitude is out of range.",
        )
    if user.longitude is not None and not (-180 <= user.longitude <= 180):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivery longitude is out of range.",
        )

    eta_values = [
        calculate_eta(
            restaurant,
            prep_by_restaurant[restaurant_id],
            user.latitude,
            user.longitude,
        )
        for restaurant_id, restaurant in restaurants_by_id.items()
    ]
    eta_minutes = max(eta_values)
    exceeds_budget = user.budget is not None and total > user.budget

    checks = [
        {
            "name": "restaurant_open",
            "status": "PASSED",
            "detail": "All selected restaurants exist and are open.",
        },
        {
            "name": "dishes_and_prices",
            "status": "PASSED",
            "detail": "Dishes verified against current database prices and quantities.",
        },
        {
            "name": "diet_and_allergens",
            "status": "PASSED",
            "detail": f"Verified for {user.diet} diet and allergen exclusions.",
        },
        {
            "name": "budget",
            "status": "WARNING" if exceeds_budget else "PASSED",
            "detail": (
                f"Order total ₹{total} exceeds saved budget of ₹{user.budget}."
                if exceeds_budget
                else f"Order total ₹{total} is within saved budget."
            ),
        },
        {
            "name": "delivery_and_total",
            "status": "PASSED",
            "detail": f"Delivery fee ₹0, ETA {eta_minutes} min, total ₹{total}.",
        },
    ]

    return items, total, eta_minutes, checks


def build_validation_checks(
    db: Session,
    user: User,
) -> list[dict]:
    _, _, _, checks = _validate_checkout_state(db, user)
    return checks


def preview_order(db: Session, user: User):
    items, total, eta_minutes, _checks = _validate_checkout_state(db, user)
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
            "delivery_fee": 0,
            "eta_minutes": eta_minutes,
            "budget": user.budget,
            "diet": user.diet,
            "allergens": list(user.allergens or []),
            **delivery_snapshot,
        },
        total=total,
        expires_at=utc_now() + timedelta(minutes=CONFIRMATION_TTL_MINUTES),
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return confirmation, items, eta_minutes


def _describe_snapshot_mismatch(
    snapshot: dict,
    current_items: list[dict],
    current_total: int,
    user: User,
) -> str | None:
    old_items = snapshot.get("items") or []
    old_by_dish = {item["dish_id"]: item for item in old_items}
    new_by_dish = {item["dish_id"]: item for item in current_items}

    if set(old_by_dish) != set(new_by_dish):
        return "Cart items changed after preview. Review the updated preview and confirm again."

    for dish_id, new_item in new_by_dish.items():
        old_item = old_by_dish[dish_id]
        if old_item["unit_price"] != new_item["unit_price"]:
            return (
                f"Price changed for {new_item['name']} "
                f"(₹{old_item['unit_price']} -> ₹{new_item['unit_price']}). "
                "Review the updated preview and confirm again."
            )
        if old_item["quantity"] != new_item["quantity"]:
            return (
                f"Quantity changed for {new_item['name']} "
                f"({old_item['quantity']} -> {new_item['quantity']}). "
                "Review the updated preview and confirm again."
            )

    if snapshot.get("total") != current_total:
        return "Order total changed after preview. Review the updated preview and confirm again."

    if snapshot.get("delivery_address") != user.delivery_address:
        return "Delivery address changed after preview. Preview the order again."
    if snapshot.get("latitude") != user.latitude or snapshot.get("longitude") != user.longitude:
        return "Delivery coordinates changed after preview. Preview the order again."

    if (
        "budget" in snapshot
        and user.budget != snapshot["budget"]
        and user.budget is not None
        and current_total > user.budget
    ):
        return (
            f"Your saved budget changed to ₹{user.budget} and the order total "
            f"(₹{current_total}) exceeds it. Review the updated preview and confirm again."
        )

    return None


def _verify_step_2_confirmation(
    db: Session,
    user: User,
    confirmation: OrderConfirmation | None,
):
    if confirmation is None or confirmation.user_id != user.id:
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

    # Independently re-validate restaurants, dishes, prices, quantities,
    # dietary/allergen profile, budget, delivery address, and ETA against DB.
    current_items, current_total, eta_minutes, checks = _validate_checkout_state(
        db,
        user,
    )
    snapshot = confirmation.cart_snapshot or {}
    mismatch = _describe_snapshot_mismatch(
        snapshot,
        current_items,
        current_total,
        user,
    )
    if mismatch is not None or confirmation.total != current_total:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=mismatch or "Cart changed after preview. Preview the order again.",
        )

    checks.append({
        "name": "confirmation_credential",
        "status": "PASSED",
        "detail": "Confirmation ID is valid, unexpired, and unused.",
    })
    return current_items, current_total, eta_minutes, checks


def verify_final_order(
    db: Session,
    user: User,
    confirmation_id: uuid.UUID,
):
    with _confirmation_lock(confirmation_id):
        confirmation = db.scalar(
            select(OrderConfirmation)
            .where(OrderConfirmation.id == confirmation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        try:
            current_items, current_total, _eta, checks = _verify_step_2_confirmation(
                db,
                user,
                confirmation,
            )
            return {
                "stage_2_status": "COMPLETED",
                "confirmation_id": confirmation.id,
                "message": "Final order verification passed.",
                "total": current_total,
                "requires_additional_confirmation": current_total > 2000,
                "validation_checks": checks,
                "fresh_preview": None,
            }
        except HTTPException as exc:
            fresh_preview = None
            can_repreview = (
                confirmation is not None
                and confirmation.user_id == user.id
                and confirmation.consumed_at is None
                and exc.status_code in {status.HTTP_400_BAD_REQUEST, status.HTTP_409_CONFLICT}
            )
            if can_repreview:
                try:
                    confirmation.consumed_at = utc_now()
                    new_conf, new_items, new_eta = preview_order(db, user)
                    new_checks = build_validation_checks(db, user)
                    fresh_preview = {
                        "confirmation_id": new_conf.id,
                        "additional_confirmation_id": None,
                        "expires_at": new_conf.expires_at,
                        "items": new_items,
                        "delivery_fee": 0,
                        "total": new_conf.total,
                        "budget": user.budget,
                        "exceeds_budget": (
                            user.budget is not None and new_conf.total > user.budget
                        ),
                        "eta_minutes": new_eta,
                        "delivery_address": user.delivery_address,
                        "requires_additional_confirmation": new_conf.total > 2000,
                        "stage_1_status": "COMPLETED",
                        "validation_checks": new_checks,
                    }
                except HTTPException:
                    db.rollback()
                    fresh_preview = None

            return {
                "stage_2_status": "FAILED",
                "confirmation_id": confirmation_id,
                "message": str(exc.detail),
                "total": fresh_preview["total"] if fresh_preview else None,
                "requires_additional_confirmation": (
                    fresh_preview["requires_additional_confirmation"]
                    if fresh_preview
                    else False
                ),
                "validation_checks": [
                    {
                        "name": "final_verification",
                        "status": "FAILED",
                        "detail": str(exc.detail),
                    }
                ],
                "fresh_preview": fresh_preview,
            }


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
    with _confirmation_lock(confirmation_id):
        confirmation = db.scalar(
            select(OrderConfirmation)
            .where(OrderConfirmation.id == confirmation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        current_items, current_total, eta_minutes, _checks = (
            _verify_step_2_confirmation(db, user, confirmation)
        )
        snapshot = confirmation.cart_snapshot or {}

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
                .execution_options(populate_existing=True)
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

        cart = get_or_create_cart(db, user)
        order = Order(
            user_id=user.id,
            status="PLACED",
            total=current_total,
            delivery_address=user.delivery_address,
            eta_minutes=int(snapshot.get("eta_minutes", eta_minutes)),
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


def sync_simulated_order_statuses(
    db: Session,
    user_id: uuid.UUID | None = None,
    step_seconds: float | None = None,
) -> int:
    effective_step = (
        settings.ORDER_SIMULATOR_STEP_SECONDS
        if step_seconds is None
        else step_seconds
    )
    if effective_step <= 0:
        return 0

    active_statuses = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY")
    statement = select(Order).where(Order.status.in_(active_statuses))
    if user_id is not None:
        statement = statement.where(Order.user_id == user_id)

    active_orders = db.scalars(statement).all()
    if not active_orders:
        return 0

    now = utc_now()
    updated_count = 0
    for order in active_orders:
        current_index = STATUS_SEQUENCE.index(order.status)
        elapsed = max(0.0, (now - as_utc(order.created_at)).total_seconds())
        target_index = min(
            len(STATUS_SEQUENCE) - 1,
            int(elapsed // effective_step),
        )
        if target_index > current_index:
            order.status = STATUS_SEQUENCE[target_index]
            updated_count += 1

    if updated_count > 0:
        db.commit()

    return updated_count


def get_owned_order(db: Session, user: User, order_id: uuid.UUID):
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )
    if order.status in {"PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"}:
        sync_simulated_order_statuses(db, user_id=user.id)
        db.refresh(order)
    return order


def list_user_orders(db: Session, user: User):
    sync_simulated_order_statuses(db, user_id=user.id)
    orders = db.scalars(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    ).all()
    if not orders:
        return []

    order_ids = [order.id for order in orders]
    all_items = db.scalars(
        select(OrderItem)
        .where(OrderItem.order_id.in_(order_ids))
        .order_by(OrderItem.id)
    ).all()
    items_by_order: dict[uuid.UUID, list[OrderItem]] = {}
    for item in all_items:
        items_by_order.setdefault(item.order_id, []).append(item)

    return [
        {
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
                for item in items_by_order.get(order.id, [])
            ],
        }
        for order in orders
    ]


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
