"""A person's standing instructions: their own, or those of the person a task answers."""

from authentikate.models import Organization, User
from kante.types import Info

from memory import models, types
from memory.owner import memory_owner, signed_in


def _of(user: User, organization: Organization) -> types.Instructions | None:
    return (
        models.Instructions.objects.for_organization(organization)
        .filter(user=user)
        .first()
    )


def instructions(info: Info) -> types.Instructions | None:
    """The instructions of the person who assigned the task, if they wrote any."""
    return _of(*memory_owner(info))


def my_instructions(info: Info) -> types.Instructions | None:
    """The caller's own instructions, if they wrote any."""
    return _of(*signed_in(info))
