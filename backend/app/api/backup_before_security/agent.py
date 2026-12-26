from fastapi import APIRouter, HTTPException, status

from app.api.schemas import AgentChatRequest, AgentChatResponse
from app.agent.agent_service import agent_service


router = APIRouter(
    prefix="/agent",
    tags=["Agent"]
)


@router.post(
    "/chat",
    response_model=AgentChatResponse,
    status_code=status.HTTP_200_OK
)
def chat_with_agent(request: AgentChatRequest):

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

    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Twiggy is temporarily unable to generate a response."
        )

    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred."
        )