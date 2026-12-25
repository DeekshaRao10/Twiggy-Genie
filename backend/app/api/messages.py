from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Conversation, Message
from app.api.schemas import MessageCreate, MessageResponse


router = APIRouter(
    prefix="/conversations",
    tags=["Messages"]
)


# ==========================================
# CREATE MESSAGE
# ==========================================

@router.post(
    "/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED
)
def create_message(
    conversation_id: UUID,
    message_data: MessageCreate,
    db: Session = Depends(get_db)
):
    conversation = db.get(Conversation, conversation_id)

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found."
        )

    if message_data.role not in ["user", "assistant", "system"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid message role."
        )

    new_message = Message(
        conversation_id=conversation_id,
        role=message_data.role,
        content=message_data.content,
        metadata_json=message_data.metadata_json
    )

    db.add(new_message)
    db.commit()
    db.refresh(new_message)

    return new_message


# ==========================================
# LIST CONVERSATION MESSAGES
# ==========================================

@router.get(
    "/{conversation_id}/messages",
    response_model=list[MessageResponse]
)
def list_messages(
    conversation_id: UUID,
    db: Session = Depends(get_db)
):
    conversation = db.get(Conversation, conversation_id)

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found."
        )

    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()

    return messages


# ==========================================
# GET SINGLE MESSAGE
# ==========================================

@router.get(
    "/messages/{message_id}",
    response_model=MessageResponse
)
def get_message(
    message_id: UUID,
    db: Session = Depends(get_db)
):
    message = db.get(Message, message_id)

    if message is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found."
        )

    return message