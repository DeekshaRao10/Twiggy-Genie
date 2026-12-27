from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    CartItemRequest,
    CartItemRemoveRequest,
    CartResponse,
    CartItemResponse,
    DishResponse,
    RestaurantResponse,
    AdditionalOrderConfirmationRequest,
    AdditionalOrderConfirmationResponse,
    FinalOrderVerificationRequest,
    FinalOrderVerificationResponse,
    OrderPreviewResponse,
    OrderPlacementRequest,
    OrderResponse,
)
from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.db.commerce_models import (
    Cart,
    Restaurant,
)
from app.services.commerce_service import (
    add_dish_to_cart,
    build_validation_checks,
    cart_contents,
    cancel_order,
    get_or_create_cart,
    get_restaurant_menu,
    get_owned_order,
    get_user_cart,
    issue_additional_confirmation,
    list_user_orders,
    order_details,
    place_order,
    preview_order,
    remove_dish_from_cart,
    search_restaurants,
    verify_final_order,
)


router = APIRouter(tags=["Commerce"])


@router.get("/restaurants", response_model=list[RestaurantResponse])
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    rating: float | None = Query(default=None, ge=0, le=5),
    availability: bool | None = None,
    available: bool | None = None,
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None,
    budget: int | None = Query(default=None, ge=1),
    max_eta: int | None = Query(default=None, ge=1),
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    effective_availability = available if available is not None else availability
    results = search_restaurants(
        db,
        current_user,
        city=city,
        cuisine=cuisine,
        rating=rating,
        available=effective_availability,
        diet=diet,
        budget=budget,
        max_eta=max_eta,
        latitude=latitude,
        longitude=longitude,
    )

    return [
        RestaurantResponse(
            id=result["restaurant"].id,
            name=result["restaurant"].name,
            city=result["restaurant"].city,
            cuisine=result["restaurant"].cuisine,
            description=result["restaurant"].description,
            latitude=result["restaurant"].latitude,
            longitude=result["restaurant"].longitude,
            rating=result["restaurant"].rating,
            open_hours=result["restaurant"].open_hours,
            is_open=result["restaurant"].is_open,
            price_band=result["restaurant"].price_band,
            eta_minutes=result["eta_minutes"],
        )
        for result in results
    ]


@router.get(
    "/restaurants/{restaurant_id}/menu",
    response_model=list[DishResponse],
)
def get_menu(
    restaurant_id: str,
    budget: int | None = Query(default=None, ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, dishes = get_restaurant_menu(db, restaurant_id, current_user, budget)
    return dishes


@router.post("/cart/items", response_model=CartResponse)
def add_cart_item(
    request: CartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = add_dish_to_cart(
        db,
        current_user,
        request.dish_id,
        request.quantity,
    )
    return build_cart_response(db, cart)


@router.delete("/cart/items/{dish_id}", response_model=CartResponse)
def remove_cart_item(
    dish_id: str,
    request: CartItemRemoveRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = remove_dish_from_cart(
        db,
        current_user,
        dish_id,
        request.quantity if request is not None else None,
    )
    return build_cart_response(db, cart)


@router.get("/cart", response_model=CartResponse)
def view_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = get_user_cart(db, current_user)
    return build_cart_response(db, cart)


def build_cart_response(db: Session, cart: Cart):
    contents = cart_contents(db, cart)
    return CartResponse(
        items=[
            CartItemResponse(
                dish=DishResponse.model_validate(item["dish"]),
                restaurant_name=(
                    item["restaurant"].name
                    if item.get("restaurant") is not None
                    else "Restaurant unavailable"
                ),
                quantity=item["quantity"],
                line_total=item["line_total"],
            )
            for item in contents["items"]
        ],
        total=contents["total"],
    )


@router.post("/orders/preview", response_model=OrderPreviewResponse)
def preview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    confirmation, items, eta_minutes = preview_order(db, current_user)
    checks = build_validation_checks(db, current_user)
    return OrderPreviewResponse(
        confirmation_id=confirmation.id,
        additional_confirmation_id=None,
        expires_at=confirmation.expires_at,
        items=items,
        delivery_fee=0,
        total=confirmation.total,
        budget=current_user.budget,
        exceeds_budget=(
            current_user.budget is not None
            and confirmation.total > current_user.budget
        ),
        eta_minutes=eta_minutes,
        delivery_address=current_user.delivery_address,
        requires_additional_confirmation=confirmation.total > 2000,
        stage_1_status="COMPLETED",
        validation_checks=checks,
    )


@router.post("/orders/verify", response_model=FinalOrderVerificationResponse)
def verify_order(
    request: FinalOrderVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return FinalOrderVerificationResponse.model_validate(
        verify_final_order(db, current_user, request.confirmation_id)
    )


@router.post(
    "/orders/confirm-additional",
    response_model=AdditionalOrderConfirmationResponse,
)
def confirm_additional_order(
    request: AdditionalOrderConfirmationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    credential = issue_additional_confirmation(
        db,
        current_user,
        request.confirmation_id,
        request.acknowledged_total,
    )
    return AdditionalOrderConfirmationResponse(
        confirmation_id=request.confirmation_id,
        additional_confirmation_id=credential.id,
        total=credential.total,
        expires_at=credential.expires_at,
    )


@router.post(
    "/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_order(
    request: OrderPlacementRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = place_order(
        db,
        current_user,
        request.confirmation_id,
        request.additional_confirmation_id,
    )
    return build_order_response(db, order)


@router.get("/orders", response_model=list[OrderResponse])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [
        OrderResponse.model_validate(item)
        for item in list_user_orders(db, current_user)
    ]


@router.get("/orders/{order_id}", response_model=OrderResponse)
def track_order(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = get_owned_order(db, current_user, order_id)
    return build_order_response(db, order)


@router.post("/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = cancel_order(db, current_user, order_id)
    return build_order_response(db, order)


def build_order_response(db: Session, order):
    return OrderResponse.model_validate(order_details(db, order))
