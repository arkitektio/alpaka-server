"""GraphQL types for the memory app."""

import datetime
from typing import Any

import strawberry
import strawberry_django
from django.db.models import QuerySet
from kante.types import Info

from memory import filters, models
from memory.enums import MemoryKind
from memory.owner import memory_owner


@strawberry_django.type(
    models.Memory,
    description="Something an assistant remembers about the person who assigned its task",
    filters=filters.MemoryFilter,
    ordering=filters.MemoryOrder,
    pagination=True,
)
class Memory:
    """A memory of the assigner's: only ever theirs, and only ever from a task they assigned."""

    @classmethod
    def get_queryset(
        cls, queryset: QuerySet[models.Memory], info: Info, **kwargs: Any
    ) -> QuerySet[models.Memory]:
        """Hold every read to the assigner of the request's task, in its organization."""
        user, organization = memory_owner(info)
        return queryset.filter(organization=organization, user=user)

    id: strawberry.ID
    name: str
    description: str
    content: str
    created_at: datetime.datetime
    updated_at: datetime.datetime

    @strawberry_django.field(description="What the memory is about")
    def kind(self) -> MemoryKind:
        return MemoryKind(self.kind)


@strawberry_django.type(
    models.Instructions,
    description="What a person wants every assistant that answers them to follow, in their own words",
)
class Instructions:
    """Standing instructions: written by the person, read by assistants in tasks they assigned."""

    id: strawberry.ID
    text: str
    updated_at: datetime.datetime
