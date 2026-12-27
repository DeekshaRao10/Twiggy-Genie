from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import User
from app.api.schemas import ProfileUpdate, UserResponse
from app.core.dependencies import get_current_user


router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.get("/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_my_profile(
    profile: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    updates = profile.model_dump(exclude_unset=True)

    if "display_name" in updates:
        cleaned_name = (updates["display_name"] or "").strip()
        if not cleaned_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Display name cannot be blank.",
            )
        updates["display_name"] = cleaned_name

    if "email" in updates:
        cleaned_email = str(updates["email"]).strip().lower()
        existing = db.scalar(
            select(User).where(
                func.lower(User.email) == cleaned_email,
                User.id != current_user.id,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered.",
            )
        updates["email"] = cleaned_email

    if "city" in updates and updates["city"] is not None:
        cleaned_city = updates["city"].strip()
        updates["city"] = cleaned_city or None

    if "delivery_address" in updates and updates["delivery_address"] is not None:
        cleaned_address = updates["delivery_address"].strip()
        updates["delivery_address"] = cleaned_address or None

    if "allergens" in updates:
        seen = set()
        normalized_allergens = []
        for allergen in updates["allergens"] or []:
            cleaned = allergen.strip().lower()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                normalized_allergens.append(cleaned)
        updates["allergens"] = normalized_allergens

    for field, value in updates.items():
        setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found."
        )

    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found."
        )

    return user