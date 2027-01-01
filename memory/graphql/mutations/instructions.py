"""Writing one's own standing instructions: for a person, never for an assistant in its task."""

from kante.types import Info

from memory import inputs, models, types
from memory.owner import signed_in

#: An assistant reads them every turn, so they stay short.
MAX_LENGTH = 8000


def set_my_instructions(
    info: Info, input: inputs.InstructionsInput
) -> types.Instructions:
    """Replace the caller's own instructions."""
    user, organization = signed_in(info)
    text = input.text.strip()
    if len(text) > MAX_LENGTH:
        raise ValueError(
            f"Instructions are at most {MAX_LENGTH} characters; these are {len(text)}"
        )
    written, _ = models.Instructions.objects.for_write().update_or_create(
        organization=organization, user=user, defaults={"text": text}
    )
    return written
