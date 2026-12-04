from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.core.exceptions import AIEmptyResponseError
from app.services import assistant

BASE = [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]


def msg(content="", calls=None):
    return SimpleNamespace(content=content, tool_calls=calls)


def call(name="search_products", args="{}", call_id="c1"):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=args))


async def test_answer_without_tools(monkeypatch):
    gen = AsyncMock(return_value=msg("Merhaba"))
    monkeypatch.setattr(assistant, "generate_with_tools", gen)

    assert await assistant.chat_with_tools(BASE) == "Merhaba"
    assert gen.await_count == 1


async def test_tool_result_is_sent_back_to_the_model(monkeypatch):
    gen = AsyncMock(
        side_effect=[msg(calls=[call(args='{"keyword":"tv"}')]), msg("Burada")]
    )
    execute = AsyncMock(return_value='{"products": []}')
    monkeypatch.setattr(assistant, "generate_with_tools", gen)
    monkeypatch.setattr(assistant, "execute_tool", execute)

    assert await assistant.chat_with_tools(BASE) == "Burada"

    execute.assert_awaited_once_with("search_products", '{"keyword":"tv"}')
    sent = gen.await_args_list[1].args[0]
    assert sent[-2]["role"] == "assistant" and sent[-2]["tool_calls"][0]["id"] == "c1"
    assert sent[-1] == {"role": "tool", "tool_call_id": "c1", "content": '{"products": []}'}


async def test_caller_messages_are_not_mutated(monkeypatch):
    gen = AsyncMock(side_effect=[msg(calls=[call()]), msg("ok")])
    monkeypatch.setattr(assistant, "generate_with_tools", gen)
    monkeypatch.setattr(assistant, "execute_tool", AsyncMock(return_value="{}"))
    original = list(BASE)

    await assistant.chat_with_tools(BASE)

    assert BASE == original


async def test_round_limit_forces_a_final_answer_without_tools(monkeypatch):
    async def fake(messages, tools, tool_choice="auto"):
        return msg("final") if tool_choice == "none" else msg(calls=[call()])

    gen = AsyncMock(side_effect=fake)
    monkeypatch.setattr(assistant, "generate_with_tools", gen)
    monkeypatch.setattr(assistant, "execute_tool", AsyncMock(return_value="{}"))

    assert await assistant.chat_with_tools(BASE) == "final"
    assert gen.await_count == settings.AI_MAX_TOOL_ROUNDS + 1


async def test_extra_calls_in_one_round_get_an_error_reply(monkeypatch):
    monkeypatch.setattr(settings, "AI_MAX_TOOL_CALLS_PER_ROUND", 2)
    calls = [call(call_id=f"c{i}") for i in range(5)]
    gen = AsyncMock(side_effect=[msg(calls=calls), msg("done")])
    execute = AsyncMock(return_value="{}")
    monkeypatch.setattr(assistant, "generate_with_tools", gen)
    monkeypatch.setattr(assistant, "execute_tool", execute)

    await assistant.chat_with_tools(BASE)

    assert execute.await_count == 2
    tool_msgs = [m for m in gen.await_args_list[1].args[0] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["c0", "c1", "c2", "c3", "c4"]
    assert "too many" in tool_msgs[-1]["content"]


@pytest.mark.parametrize("content", ["", "   ", None])
async def test_empty_final_answer_raises(monkeypatch, content):
    monkeypatch.setattr(
        assistant, "generate_with_tools", AsyncMock(return_value=msg(content))
    )
    with pytest.raises(AIEmptyResponseError):
        await assistant.chat_with_tools(BASE)


async def test_first_round_forces_a_tool_call_then_auto(monkeypatch):
    gen = AsyncMock(side_effect=[msg(calls=[call()]), msg("ok")])
    monkeypatch.setattr(assistant, "generate_with_tools", gen)
    monkeypatch.setattr(assistant, "execute_tool", AsyncMock(return_value="{}"))

    await assistant.chat_with_tools(BASE)

    assert [c.kwargs["tool_choice"] for c in gen.await_args_list] == ["required", "auto"]


async def test_forcing_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "AI_FORCE_TOOL_FIRST_ROUND", False)
    gen = AsyncMock(return_value=msg("hi"))
    monkeypatch.setattr(assistant, "generate_with_tools", gen)

    await assistant.chat_with_tools(BASE)

    assert gen.await_args.kwargs["tool_choice"] == "auto"


async def test_empty_answer_is_retried_once_without_tools(monkeypatch):
    gen = AsyncMock(side_effect=[msg("   "), msg("Tamam")])
    monkeypatch.setattr(assistant, "generate_with_tools", gen)

    assert await assistant.chat_with_tools(BASE) == "Tamam"
    assert gen.await_count == 2
    assert gen.await_args.kwargs["tool_choice"] == "none"


async def test_final_answer_request_includes_a_nudge(monkeypatch):
    async def fake(messages, tools, tool_choice="auto"):
        return msg("final") if tool_choice == "none" else msg(calls=[call()])

    gen = AsyncMock(side_effect=fake)
    monkeypatch.setattr(assistant, "generate_with_tools", gen)
    monkeypatch.setattr(assistant, "execute_tool", AsyncMock(return_value="{}"))

    assert await assistant.chat_with_tools(BASE) == "final"

    last_messages = gen.await_args_list[-1].args[0]
    assert last_messages[-1] == {"role": "user", "content": assistant.FINAL_NUDGE}
