import logging
import time
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File,
    Form,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.schemas import AgentChatRequest, AgentChatResponse
from app.agent.agent_service import agent_service
from app.db.database import get_db
from app.db.models import User, Conversation
from app.core.dependencies import get_current_user, oauth2_scheme


router = APIRouter(prefix="/agent", tags=["Agent"])
logger = logging.getLogger(__name__)

MAX_FILES = 5
MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_TOTAL_SIZE = 20 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
}


def validate_file(filename: str, content: bytes):
    import os

    extension = os.path.splitext(filename.lower())[1]

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {extension}",
        )

    mime_type = ALLOWED_EXTENSIONS[extension]

    if not content:
        raise HTTPException(
            status_code=400,
            detail=f"{filename} is empty.",
        )

    if mime_type == "image/jpeg":
        valid = content.startswith(b"\xff\xd8\xff")

    elif mime_type == "image/png":
        valid = content.startswith(b"\x89PNG\r\n\x1a\n")

    elif mime_type == "image/webp":
        valid = (
            len(content) >= 12
            and content.startswith(b"RIFF")
            and content[8:12] == b"WEBP"
        )

    elif mime_type == "application/pdf":
        valid = content.startswith(b"%PDF-")

    elif mime_type == "text/plain":
        try:
            decoded = content.decode("utf-8")
            valid = "\x00" not in decoded
        except UnicodeDecodeError:
            valid = False

    else:
        valid = False

    if not valid:
        raise HTTPException(
            status_code=400,
            detail=f"{filename} does not contain a valid {mime_type} file.",
        )

    return {
        "filename": os.path.basename(filename)[:150],
        "mime_type": mime_type,
        "data": content,
    }


@router.post(
    "/chat",
    response_model=AgentChatResponse,
    status_code=status.HTTP_200_OK,
)
async def chat_with_agent(
    request: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    access_token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    request_started_at = time.perf_counter()
    logger.info(
        "agent_timing stage=api_request_start endpoint=chat"
    )

    conversation_lookup_started_at = time.perf_counter()
    conversation = db.get(Conversation, request.conversation_id)
    logger.info(
        "agent_timing stage=api_conversation_db "
        "duration_ms=%.1f",
        (time.perf_counter() - conversation_lookup_started_at) * 1000,
    )

    if conversation is None or conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    db.close()
    request_status = "error"
    try:
        response = await agent_service.process_message(
            message=request.message,
            conversation_id=request.conversation_id,
            access_token=access_token,
            verified_user_id=current_user.id,
        )

        request_status = "complete"
        return AgentChatResponse(
            conversation_id=request.conversation_id,
            user_message=request.message,
            assistant_response=response,
        )

    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))

    except RuntimeError:
        raise HTTPException(
            status_code=503,
            detail="Twiggy is temporarily unable to generate a response.",
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred.",
        )
    finally:
        logger.info(
            "agent_timing stage=api_response_total "
            "endpoint=chat duration_ms=%.1f status=%s",
            (time.perf_counter() - request_started_at) * 1000,
            request_status,
        )


@router.post("/chat/stream")
async def stream_chat_with_agent(
    conversation_id: UUID = Form(...),
    message: str = Form(""),
    files: list[UploadFile] = File(default=[]),
    current_user: User = Depends(get_current_user),
    access_token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    request_started_at = time.perf_counter()
    logger.info(
        "agent_timing stage=api_request_start "
        "endpoint=chat_stream"
    )

    conversation_lookup_started_at = time.perf_counter()
    conversation = db.get(Conversation, conversation_id)
    logger.info(
        "agent_timing stage=api_conversation_db "
        "duration_ms=%.1f",
        (time.perf_counter() - conversation_lookup_started_at) * 1000,
    )

    if conversation is None or conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    db.close()

    if len(files) > MAX_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"You can upload a maximum of {MAX_FILES} files.",
        )

    if not message.strip() and not files:
        raise HTTPException(
            status_code=400,
            detail="Enter a message or attach a file.",
        )

    attachments = []
    total_size = 0

    try:
        for uploaded_file in files:
            content = await uploaded_file.read(MAX_FILE_SIZE + 1)

            if len(content) > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=413,
                    detail=f"{uploaded_file.filename} exceeds the 10 MB limit.",
                )

            total_size += len(content)

            if total_size > MAX_TOTAL_SIZE:
                raise HTTPException(
                    status_code=413,
                    detail="Total attachment size cannot exceed 20 MB.",
                )

            attachments.append(
                validate_file(
                    uploaded_file.filename or "attachment",
                    content,
                )
            )

    finally:
        for uploaded_file in files:
            await uploaded_file.close()

    if attachments:
        raise HTTPException(
            status_code=501,
            detail="File attachments are not supported by chat yet.",
        )

    async def response_chunks():
        request_status = "error"
        first_chunk_logged = False
        try:
            async for chunk in agent_service.stream_message(
                message=message,
                conversation_id=conversation_id,
                access_token=access_token,
                verified_user_id=current_user.id,
            ):
                if not first_chunk_logged:
                    first_chunk_logged = True
                    logger.info(
                        "agent_timing stage=api_first_chunk "
                        "endpoint=chat_stream duration_ms=%.1f",
                        (time.perf_counter() - request_started_at) * 1000,
                    )
                yield chunk
            request_status = "complete"
        finally:
            logger.info(
                "agent_timing stage=api_response_total "
                "endpoint=chat_stream duration_ms=%.1f status=%s",
                (time.perf_counter() - request_started_at) * 1000,
                request_status,
            )

    return StreamingResponse(
        response_chunks(),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )