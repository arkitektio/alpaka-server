"""A provider's API key: the one stored on it, or the requesting user's own from Lok.

A provider with ``api_key_setting`` never falls back to its stored key: litellm would read the
process environment for a missing one.
"""

from typing import TYPE_CHECKING

from arkitekt_service import user_settings
from authentikate.vars import get_token

from alpaka_server.contract import API_KEY_SETTINGS

if TYPE_CHECKING:
    from llm.models import Provider


class ProviderKeyError(Exception):
    """A setting-backed provider has no key to use."""


class ProviderKeyMissing(ProviderKeyError):
    """The requesting user has not set the key the provider asks for."""

    def __init__(self, provider: "Provider", slot: str) -> None:
        super().__init__(
            f"Provider '{provider.name}' uses your own {slot}: set it in your Lok settings."
        )
        self.extensions = {"code": "PROVIDER_KEY_MISSING", "setting": slot}


class NoRequestingUser(ProviderKeyError):
    """A setting-backed provider was used where no user is asking (a background job)."""


def validate_setting(slot: str | None) -> None:
    """Refuse a slot this service did not declare (Lok would never hand it out)."""
    if slot and slot not in API_KEY_SETTINGS:
        raise ValueError(
            f"Unknown API key setting '{slot}'. Choose one of: {', '.join(API_KEY_SETTINGS)}."
        )


def _slot(provider: "Provider") -> str | None:
    return getattr(provider, "api_key_setting", None) or None


def _token(provider: "Provider", slot: str) -> str:
    token = get_token()
    if token is None:
        raise NoRequestingUser(
            f"Provider '{provider.name}' uses each user's own {slot}, and no user is asking."
        )
    return token.raw


async def aprovider_key(provider: "Provider") -> str | None:
    """The key to call ``provider`` with, for the user of the current request."""
    slot = _slot(provider)
    if slot is None:
        return provider.api_key
    try:
        values = await user_settings.aresolve(
            _token(provider, slot), [slot], required=[slot]
        )
    except user_settings.SettingMissing as e:
        raise ProviderKeyMissing(provider, slot) from e
    return values[slot]


def provider_key(provider: "Provider") -> str | None:
    """:func:`aprovider_key`, for sync code."""
    slot = _slot(provider)
    if slot is None:
        return provider.api_key
    try:
        values = user_settings.resolve(_token(provider, slot), [slot], required=[slot])
    except user_settings.SettingMissing as e:
        raise ProviderKeyMissing(provider, slot) from e
    return values[slot]


def forget_refused(provider: "Provider") -> None:
    """The provider refused the user's key (401): ask Lok again next time."""
    slot = _slot(provider)
    token = get_token()
    if slot is not None and token is not None:
        user_settings.invalidate(token.raw, slot)
