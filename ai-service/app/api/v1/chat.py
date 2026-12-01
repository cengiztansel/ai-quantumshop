import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from redis.asyncio import Redis

from app.api.deps import rate_limited_identity
from app.core.prompts import SHOP_ASSISTANT_SYSTEM
from app.core.redis import get_redis
from app.services.history import append_turn, load_history
from app.services.openai_service import generate_chat

router = APIRouter()


class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=4000,
        description="User message"
    )
    session_id: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z0-9_-]{8,64}$",
        description="Omit to start a new conversation; reuse the returned id to continue it",
    )


class ChatResponse(BaseModel):

    message: str
    response: str
    session_id: str


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    identity: str = Depends(rate_limited_identity),
    redis: Redis = Depends(get_redis),
):
    session_id = request.session_id or uuid.uuid4().hex

    history = await load_history(redis, identity, session_id)
    messages = [
        {"role": "system", "content": SHOP_ASSISTANT_SYSTEM},
        *history,
        {"role": "user", "content": request.message},
    ]

    answer = await generate_chat(messages)

    # Yalnızca başarılı turlar kaydedilir; hatalı çağrı geçmişi kirletmez.
    await append_turn(redis, identity, session_id, request.message, answer)

    return ChatResponse(
        message=request.message, response=answer, session_id=session_id
    )
