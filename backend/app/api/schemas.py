from datetime import datetime
from uuid import UUID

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
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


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