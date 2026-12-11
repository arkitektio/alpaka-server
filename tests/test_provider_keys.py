"""A provider naming a Lok setting is called with the user's key, never its stored one."""

import types
from typing import Any, cast

import pytest
from arkitekt_service import user_settings
from authentikate.vars import token_var

from llm.keys import NoRequestingUser, aprovider_key


@pytest.mark.asyncio
async def test_a_setting_backed_provider_gets_the_users_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = []

    async def aresolve(
        token: str, keys: list[str], required: tuple[str, ...] = ()
    ) -> dict[str, str | None]:
        asked.append((token, list(keys), list(required)))
        return {"openai_api_key": "sk-user"}

    monkeypatch.setattr(user_settings, "aresolve", aresolve)
    # Stands in for a Provider row: aprovider_key reads only these.
    provider = cast(
        Any,
        types.SimpleNamespace(
            name="OpenAI", api_key="sk-stored", api_key_setting="openai_api_key"
        ),
    )

    reset = token_var.set(cast(Any, types.SimpleNamespace(raw="the.users.token")))
    try:
        assert await aprovider_key(provider) == "sk-user"
    finally:
        token_var.reset(reset)
    assert asked == [("the.users.token", ["openai_api_key"], ["openai_api_key"])]

    # No user asking: refused, not the stored key.
    with pytest.raises(NoRequestingUser):
        await aprovider_key(provider)
