import json
import logging

from app.core.config import settings
from app.core.exceptions import AIEmptyResponseError
from app.services.openai_service import generate_with_tools
from app.services.tools import execute_tool, get_tool_definitions

logger = logging.getLogger(__name__)

FINAL_NUDGE = (
    "You have used all available tool calls. Answer the user's question now in plain "
    "text, using only the information in the tool results above. If nothing was "
    "found, say so."
)


def _require_text(message) -> str:
    content = (message.content or "").strip()
    if not content:
        raise AIEmptyResponseError()
    return content


async def _text_or_retry(message, working: list[dict]) -> str:
    """Boş metin gelirse bir kez, araçsız olarak yeniden ister."""
    content = (message.content or "").strip()
    if content:
        return content
    logger.warning("Model returned empty text, retrying once without tools")
    retry = await generate_with_tools(working, get_tool_definitions(), tool_choice="none")
    return _require_text(retry)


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
            working, get_tool_definitions(), tool_choice=choice
        )
        calls = message.tool_calls or []
        if not calls:
            return await _text_or_retry(message, working)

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
    working.append({"role": "user", "content": FINAL_NUDGE})
    final = await generate_with_tools(working, get_tool_definitions(), tool_choice="none")
    return await _text_or_retry(final, working)
