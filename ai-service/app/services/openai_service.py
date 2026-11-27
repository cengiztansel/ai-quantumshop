from openai import AsyncOpenAI

from app.core.config import settings


client = AsyncOpenAI(
    api_key=settings.OPENAI_API_KEY
)


async def generate_response(message: str) -> str:

    response = await client.responses.create(
        model=settings.OPENAI_MODEL,
        input=message
    )

    return response.output_text
