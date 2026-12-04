import json
import logging

from app.core.config import settings
from app.core.exceptions import AIEmptyResponseError
from app.services.openai_service import generate_with_tools
from app.services.tools import TOOL_DEFINITIONS, execute_tool

logger = logging.getLogger(__name__)


def _require_text(message) -> str:
    content = (message.content or "").strip()
    if not content:
        raise AIEmptyResponseError()
    return content


def _assistant_tool_message(message, calls) -> dict:
    return {
        "role": "assistant",
        "content": message.content or "",
        "tool_calls": [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.function.name, "arguments": c.function.arguments},
            }
            for c in calls
        ],
    }


async def chat_with_tools(messages: list[dict]) -> str:
    """Model araç isteyebilir; sınırlı sayıda turda sonuçları ekleyip nihai yanıtı alır.

    İlk turda araç çağrısı zorunludur (AI_FORCE_TOOL_FIRST_ROUND): model, ürün
    sorularını katalog verisine bakmadan cevaplayamaz.
    """
    working = list(messages)

    for round_index in range(settings.AI_MAX_TOOL_ROUNDS):
        choice = (
            "required"
            if round_index == 0 and settings.AI_FORCE_TOOL_FIRST_ROUND
            else "auto"
        )
        message = await generate_with_tools(
            working, TOOL_DEFINITIONS, tool_choice=choice
        )
        calls = message.tool_calls or []
        if not calls:
            return _require_text(message)

        logger.info("Model requested %d tool call(s)", len(calls))
        working.append(_assistant_tool_message(message, calls))

        # Her tool_call_id'ye mutlaka bir yanıt dönmeli; fazlası reddedilir.
        for index, call in enumerate(calls):
            if index >= settings.AI_MAX_TOOL_CALLS_PER_ROUND:
                result = json.dumps({"error": "too many tool calls in one step"})
            else:
                result = await execute_tool(call.function.name, call.function.arguments)
            working.append({"role": "tool", "tool_call_id": call.id, "content": result})

    logger.warning("Tool round limit reached, requesting final answer without tools")
    final = await generate_with_tools(working, TOOL_DEFINITIONS, tool_choice="none")
    return _require_text(final)
