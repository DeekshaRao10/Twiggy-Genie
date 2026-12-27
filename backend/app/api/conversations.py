from copy import deepcopy
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import User, Conversation, Message
from app.api.schemas import (
    ConversationCreate,
    ConversationUpdate,
    ConversationResponse,
)
from app.core.dependencies import get_current_user


router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)


class ConversationBranchRequest(BaseModel):
    through_message_id: UUID | None = None
    title: str | None = Field(default=None, max_length=255)


def get_owned_conversation(
    conversation_id: UUID,
    current_user: User,
    db: Session,
):
    conversation = db.get(Conversation, conversation_id)

    if conversation is None or conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    return conversation


@router.post(
    "/",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    conversation_data: ConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if conversation_data.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    new_conversation = Conversation(
        user_id=current_user.id,
        title=conversation_data.title,
    )

    db.add(new_conversation)
    db.commit()
    db.refresh(new_conversation)

    return new_conversation


@router.post(
    "/{conversation_id}/branch",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def branch_conversation(
    conversation_id: UUID,
    branch_data: ConversationBranchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    source = get_owned_conversation(
        conversation_id,
        current_user,
        db,
    )

    source_messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == source.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()

    messages_to_copy = []

    if branch_data.through_message_id is not None:
        selected_index = next(
            (
                index
                for index, item in enumerate(source_messages)
                if item.id == branch_data.through_message_id
            ),
            None,
        )

        if selected_index is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Message not found in this conversation.",
            )

        messages_to_copy = source_messages[:selected_index + 1]

    new_conversation = Conversation(
        user_id=current_user.id,
        title=(
            branch_data.title.strip()
            if branch_data.title and branch_data.title.strip()
            else f"{source.title or 'Conversation'} (edited)"
        ),
    )

    try:
        db.add(new_conversation)
        db.flush()

        for original in messages_to_copy:
            copied_message = Message(
                conversation_id=new_conversation.id,
                role=original.role,
                content=original.content,
                metadata_json=deepcopy(original.metadata_json),
                created_at=original.created_at,
            )
            db.add(copied_message)

        db.commit()
        db.refresh(new_conversation)

    except Exception:
        db.rollback()
        raise

    return new_conversation


@router.get(
    "/user/{user_id}",
    response_model=list[ConversationResponse],
)
def list_user_conversations(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    conversations = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(
            Conversation.updated_at.desc(),
            Conversation.created_at.desc(),
        )
    ).all()

    return conversations


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
)
def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_owned_conversation(
        conversation_id,
        current_user,
        db,
    )


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
)
def update_conversation(
    conversation_id: UUID,
    conversation_data: ConversationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = get_owned_conversation(
        conversation_id,
        current_user,
        db,
    )

    conversation.title = conversation_data.title

    db.commit()
    db.refresh(conversation)

    return conversation


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = get_owned_conversation(
        conversation_id,
        current_user,
        db,
    )

    db.delete(conversation)
    db.commit()

    return None