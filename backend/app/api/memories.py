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
from app.core.dependencies import get_current_user


router = APIRouter(
    prefix="/memories",
    tags=["Memories"]
)


def get_owned_memory(
    memory_id: UUID,
    current_user: User,
    db: Session
):
    memory = db.get(Memory, memory_id)

    if memory is None or memory.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found."
        )

    return memory


@router.post(
    "/user/{user_id}",
    response_model=MemoryResponse,
    status_code=status.HTTP_201_CREATED
)
def create_memory(
    user_id: UUID,
    memory_data: MemoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found."
        )

    new_memory = Memory(
        user_id=current_user.id,
        content=memory_data.content,
        memory_type=memory_data.memory_type,
        importance=memory_data.importance,
        metadata_json=memory_data.metadata_json
    )

    db.add(new_memory)
    db.commit()
    db.refresh(new_memory)

    return new_memory


@router.get(
    "/user/{user_id}",
    response_model=list[MemoryResponse]
)
def list_user_memories(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found."
        )

    return db.scalars(
        select(Memory)
        .where(Memory.user_id == current_user.id)
        .order_by(Memory.created_at.desc())
    ).all()


@router.get(
    "/{memory_id}",
    response_model=MemoryResponse
)
def get_memory(
    memory_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return get_owned_memory(memory_id, current_user, db)


@router.patch(
    "/{memory_id}",
    response_model=MemoryResponse
)
def update_memory(
    memory_id: UUID,
    memory_data: MemoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    memory = get_owned_memory(memory_id, current_user, db)

    update_data = memory_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(memory, field, value)

    db.commit()
    db.refresh(memory)

    return memory


@router.delete(
    "/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_memory(
    memory_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    memory = get_owned_memory(memory_id, current_user, db)

    db.delete(memory)
    db.commit()

    return None