from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import User, Memory
from app.api.schemas import (
    MemoryCreate,
    MemoryUpdate,
    MemoryResponse
)


router = APIRouter(
    prefix="/memories",
    tags=["Memories"]
)


# ==========================================
# CREATE MEMORY
# ==========================================

@router.post(
    "/user/{user_id}",
    response_model=MemoryResponse,
    status_code=status.HTTP_201_CREATED
)
def create_memory(
    user_id: UUID,
    memory_data: MemoryCreate,
    db: Session = Depends(get_db)
):
    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found."
        )

    new_memory = Memory(
        user_id=user_id,
        content=memory_data.content,
        memory_type=memory_data.memory_type,
        importance=memory_data.importance,
        metadata_json=memory_data.metadata_json
    )

    db.add(new_memory)
    db.commit()
    db.refresh(new_memory)

    return new_memory


# ==========================================
# LIST USER MEMORIES
# ==========================================

@router.get(
    "/user/{user_id}",
    response_model=list[MemoryResponse]
)
def list_user_memories(
    user_id: UUID,
    db: Session = Depends(get_db)
):
    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found."
        )

    memories = db.scalars(
        select(Memory)
        .where(Memory.user_id == user_id)
        .order_by(Memory.created_at.desc())
    ).all()

    return memories


# ==========================================
# GET SINGLE MEMORY
# ==========================================

@router.get(
    "/{memory_id}",
    response_model=MemoryResponse
)
def get_memory(
    memory_id: UUID,
    db: Session = Depends(get_db)
):
    memory = db.get(Memory, memory_id)

    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found."
        )

    return memory


# ==========================================
# UPDATE MEMORY
# ==========================================

@router.patch(
    "/{memory_id}",
    response_model=MemoryResponse
)
def update_memory(
    memory_id: UUID,
    memory_data: MemoryUpdate,
    db: Session = Depends(get_db)
):
    memory = db.get(Memory, memory_id)

    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found."
        )

    update_data = memory_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(memory, field, value)

    db.commit()
    db.refresh(memory)

    return memory


# ==========================================
# DELETE MEMORY
# ==========================================

@router.delete(
    "/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_memory(
    memory_id: UUID,
    db: Session = Depends(get_db)
):
    memory = db.get(Memory, memory_id)

    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found."
        )

    db.delete(memory)
    db.commit()