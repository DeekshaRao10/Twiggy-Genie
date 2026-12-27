
from datetime import datetime
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ==========================================
# USER SCHEMAS
# ==========================================

class UserCreate(BaseModel):
    email: EmailStr
    display_name: str | None = None


class UserResponse(BaseModel):
    id: UUID
    email: EmailStr | None
    display_name: str | None
    diet: str
    allergens: list[str]
    city: str | None
    budget: int
    delivery_address: str | None
    latitude: float | None
    longitude: float | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    allergens: list[str] | None = None
    city: str | None = None
    budget: int | None = Field(default=None, ge=1, le=100000)
    delivery_address: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


# ==========================================
# CONVERSATION SCHEMAS
# ==========================================

class ConversationCreate(BaseModel):
    user_id: UUID
    title: str | None = None


class ConversationUpdate(BaseModel):
    title: str


class ConversationResponse(BaseModel):
    id: UUID
    user_id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# MESSAGE SCHEMAS
# ==========================================

class MessageCreate(BaseModel):
    role: str
    content: str
    metadata_json: dict | None = None


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    metadata_json: dict | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# MEMORY SCHEMAS
# ==========================================

class MemoryCreate(BaseModel):
    content: str
    memory_type: str = "general"
    importance: float = Field(default=1.0, ge=0.0, le=10.0)
    metadata_json: dict | None = None


class MemoryUpdate(BaseModel):
    content: str | None = None
    memory_type: str | None = None
    importance: float | None = Field(default=None, ge=0.0, le=10.0)
    metadata_json: dict | None = None


class MemoryResponse(BaseModel):
    id: UUID
    user_id: UUID
    content: str
    memory_type: str
    importance: float
    metadata_json: dict | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# AGENT CHAT SCHEMAS
# ==========================================

class AgentChatRequest(BaseModel):
    conversation_id: UUID
    message: str = Field(min_length=1)


class AgentChatResponse(BaseModel):
    conversation_id: UUID
    user_message: str
    assistant_response: str

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    budget: int = Field(default=500, ge=1, le=100000)


class EvalTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: UUID


# ==========================================
# COMMERCE SCHEMAS
# ==========================================

class CartItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=10)
    quantity: int = Field(default=1, ge=1, le=20)


class CartItemRemoveRequest(BaseModel):
    quantity: int | None = Field(default=None, ge=1, le=20)


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float

    model_config = ConfigDict(from_attributes=True)


class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str | None
    latitude: float
    longitude: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    eta_minutes: int | None = None

    model_config = ConfigDict(from_attributes=True)


class CartItemResponse(BaseModel):
    dish: DishResponse
    restaurant_name: str
    quantity: int
    line_total: int


class CartResponse(BaseModel):
    items: list[CartItemResponse]
    total: int


class OrderPreviewItemResponse(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class ValidationCheckResponse(BaseModel):
    name: str
    status: Literal["PASSED", "WARNING", "FAILED"]
    detail: str


class OrderPreviewResponse(BaseModel):
    confirmation_id: UUID
    additional_confirmation_id: UUID | None = None
    expires_at: datetime
    items: list[OrderPreviewItemResponse]
    delivery_fee: int = 0
    total: int
    budget: int | None = None
    exceeds_budget: bool = False
    eta_minutes: int
    delivery_address: str | None
    requires_additional_confirmation: bool
    stage_1_status: Literal["COMPLETED", "FAILED"] = "COMPLETED"
    validation_checks: list[ValidationCheckResponse] = Field(default_factory=list)


class FinalOrderVerificationRequest(BaseModel):
    confirmation_id: UUID


class FinalOrderVerificationResponse(BaseModel):
    stage_2_status: Literal["COMPLETED", "FAILED"]
    confirmation_id: UUID
    message: str
    total: int | None = None
    requires_additional_confirmation: bool = False
    validation_checks: list[ValidationCheckResponse] = Field(default_factory=list)
    fresh_preview: OrderPreviewResponse | None = None


class OrderPlacementRequest(BaseModel):
    confirmation_id: UUID
    additional_confirmation_id: UUID | None = None


class AdditionalOrderConfirmationRequest(BaseModel):
    confirmation_id: UUID
    acknowledged_total: int = Field(ge=2001)


class AdditionalOrderConfirmationResponse(BaseModel):
    confirmation_id: UUID
    additional_confirmation_id: UUID
    total: int
    expires_at: datetime


class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderResponse(BaseModel):
    id: UUID
    status: str
    total: int
    delivery_address: str
    eta_minutes: int
    created_at: datetime
    items: list[OrderItemResponse]
