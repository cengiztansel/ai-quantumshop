from openai import AsyncOpenAI

from app.core.config import settings


client = AsyncOpenAI(
    base_url=settings.NVIDIA_BASE_URL,
    api_key=settings.NVIDIA_API_KEY
)


async def generate_response(message: str) -> str:

    response = await client.chat.completions.create(
        model=settings.NVIDIA_MODEL,
        messages=[
            {
                "role": "user",
                "content": message
            }
        ],
        max_tokens=1024,
        temperature=1.0,
        top_p=0.95,
        extra_body={
            "chat_template_kwargs": {
                "enable_thinking": False
            }
        }
    )

    return response.choices[0].message.content or ""