from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from uuid import uuid4

from app.api.schemas import (
    RegisterRequest,
    LoginRequest,
    TokenResponse,
    UserResponse,
    EvalTokenRequest,
    EvalTokenResponse
)

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token
)

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.db.models import User


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

eval_router = APIRouter(
    prefix="/eval",
    tags=["Evaluation"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db)
):

    existing_user = db.scalar(
        select(User).where(User.email == data.email)
    )

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email already registered."
        )

    user = User(
        email=data.email,
        display_name=data.display_name,
        password_hash=hash_password(data.password)
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


@router.post(
    "/login",
    response_model=TokenResponse
)
def login(
    data: LoginRequest,
    db: Session = Depends(get_db)
):

    user = db.scalar(
        select(User).where(User.email == data.email)
    )

    if (
        user is None
        or user.password_hash is None
        or not verify_password(data.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password."
        )

    token = create_access_token(user.id)

    return {
        "access_token": token,
        "token_type": "bearer"
    }


@router.get(
    "/me",
    response_model=UserResponse
)
def get_me(
    current_user: User = Depends(get_current_user)
):
    return current_user


@eval_router.post(
    "/token",
    response_model=EvalTokenResponse,
    status_code=status.HTTP_201_CREATED
)
def create_evaluation_token(
    data: EvalTokenRequest,
    db: Session = Depends(get_db)
):
    user = User(
        email=f"eval-{uuid4()}@twiggy.local",
        display_name="Twiggy Evaluation User",
        password_hash=None,
        diet=data.diet,
        allergens=[allergen.strip().lower() for allergen in data.allergens if allergen.strip()],
        city=data.city.strip(),
        budget=data.budget
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)

    return EvalTokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.id
    )