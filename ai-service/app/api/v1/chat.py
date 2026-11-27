from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.openai_service import generate_response

router = APIRouter()


class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=4000,
        description="User message"
    )


class ChatResponse(BaseModel):

    message: str
    response: str


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):

    try:

        ai_response = await generate_response(
            request.message
        )

        return ChatResponse(
            message=request.message,
            response=ai_response
        )

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail="AI service is temporarily unavailable."
        ) from exc
