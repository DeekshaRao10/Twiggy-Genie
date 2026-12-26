from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.schemas import AgentChatRequest, AgentChatResponse
from app.agent.agent_service import agent_service
from app.db.database import get_db
from app.db.models import User, Conversation
from app.core.dependencies import get_current_user


router = APIRouter(
    prefix="/agent",
    tags=["Agent"]
)


@router.post(
    "/chat",
    response_model=AgentChatResponse,
    status_code=status.HTTP_200_OK
)
def chat_with_agent(
    request: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    conversation = db.get(
        Conversation, request.conversation_id
    )

    if conversation is None or conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found."
        )

    try:
        response = agent_service.process_message(
            message=request.message,
            conversation_id=request.conversation_id
        )

        return AgentChatResponse(
            conversation_id=request.conversation_id,
            user_message=request.message,
            assistant_response=response
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error)
        )

    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Twiggy is temporarily unable to generate a response."
        )

    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred."
        )


@router.post("/chat/stream")
def stream_chat_with_agent(
    request: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    conversation = db.get(
        Conversation,
        request.conversation_id
    )

    if conversation is None or conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found."
        )

    return StreamingResponse(
        agent_service.stream_message(
            message=request.message,
            conversation_id=request.conversation_id
        ),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )