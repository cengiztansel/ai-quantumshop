from fastapi import APIRouter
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
    # Provider hataları AIServiceError olarak yükselir ve main.py'deki
    # exception handler tarafından HTTP yanıtına çevrilir.
    ai_response = await generate_response(request.message)

    return ChatResponse(
        message=request.message,
        response=ai_response
    )