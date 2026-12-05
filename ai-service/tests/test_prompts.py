from app.core import prompts
from app.core.config import settings


def test_semantic_guidance_is_included_only_when_enabled(monkeypatch):
    monkeypatch.setattr(settings, "AI_SEMANTIC_SEARCH_ENABLED", True)
    assert "semantic_search_products" in prompts.get_system_prompt()
    monkeypatch.setattr(settings, "AI_SEMANTIC_SEARCH_ENABLED", False)
    assert "semantic_search_products" not in prompts.get_system_prompt()


def test_prompt_demands_the_users_language():
    assert "language of the user" in prompts.SHOP_ASSISTANT_SYSTEM
