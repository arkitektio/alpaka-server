import strawberry
import strawberry_django
from arkitekt_service.collaborations.filters import SharingFilterMixin
from django.db.models import Q, QuerySet
from kante.types import Info
from strawberry import auto

from alpaka_server.descriptors import REQUIRES_DESCRIPTION, DescriptorConstraintInput
from alpaka_server.descriptors import requires as descriptor_requires
from embeddings.search import hybrid_search
from kammer import models
from vector import inputs as vector_inputs


@strawberry_django.order_type(models.Message)
class MessageOrder:
    created_at: auto


@strawberry_django.filter_type(models.Message)
class MessageFilter(SharingFilterMixin):
    @strawberry_django.filter_field
    def ids(self, value: list[strawberry.ID], prefix: str) -> Q:
        return Q(**{f"{prefix}id__in": value})

    @strawberry_django.filter_field
    def search(self, value: str, prefix: str) -> Q:
        return Q(**{f"{prefix}text__icontains": value})

    @strawberry_django.filter_field(description=REQUIRES_DESCRIPTION)
    def requires(self, value: list[DescriptorConstraintInput], prefix: str) -> Q:
        """A port\'s ``requires``, on the stored descriptors."""
        return descriptor_requires(models.Message, value, prefix)


@strawberry_django.order_type(models.Agent)
class AgentOrder:
    name: auto


@strawberry_django.filter_type(models.Agent)
class AgentFilter:
    @strawberry_django.filter_field
    def ids(self, value: list[strawberry.ID], prefix: str) -> Q:
        return Q(**{f"{prefix}id__in": value})

    @strawberry_django.filter_field
    def search(self, value: str, prefix: str) -> Q:
        return Q(**{f"{prefix}name__icontains": value})


@strawberry_django.order_type(models.Room)
class RoomOrder:
    created_at: auto
    title: auto

    @strawberry_django.order_field(
        description="By the newest message, or the room's creation when it has none: DESC lists the rooms with recent activity first"
    )
    def last_message_at(
        self,
        queryset: QuerySet,
        info: Info,
        value: strawberry_django.Ordering,
        prefix: str,
    ) -> tuple[QuerySet, list]:
        """Annotate the room's latest activity and order by it."""
        return queryset.annotate(_last_message_at=models.room_last_activity(prefix)), [
            value.resolve("_last_message_at")
        ]


@strawberry_django.filter_type(models.Room)
class RoomFilter(SharingFilterMixin):
    @strawberry_django.filter_field
    def ids(self, value: list[strawberry.ID], prefix: str) -> Q:
        return Q(**{f"{prefix}id__in": value})

    @strawberry_django.filter_field(
        description="Search by title: a case-insensitive substring, or semantic similarity of the query to the room's title and description. Substring matches rank first, then by similarity; an explicit `ordering` replaces that ranking."
    )
    def search(
        self, info: Info, queryset: QuerySet, value: str, prefix: str
    ) -> tuple[QuerySet, Q]:
        """Annotate the distance and OR the semantic predicate onto the substring one."""
        return hybrid_search(
            queryset, prefix, value, Q(**{f"{prefix}title__icontains": value})
        )

    @strawberry_django.filter_field
    def talking_about(
        self,
        value: vector_inputs.StructureInput,
        queryset: QuerySet,
        prefix: str,
    ) -> tuple[QuerySet, Q]:
        structure = models.Structure.objects.filter(
            object=value.object, identifier=value.identifier
        ).first()
        if not structure:
            return queryset.none(), Q()
        return queryset, Q(**{f"{prefix}contextual_structures": structure})

    @strawberry_django.filter_field(
        description="true: only rooms you opened; false: only those others did"
    )
    def mine(self, info: Info, value: bool, prefix: str) -> Q:
        opened = Q(**{f"{prefix}creator": info.context.request.user})
        return opened if value else ~opened

    @strawberry_django.filter_field(description=REQUIRES_DESCRIPTION)
    def requires(self, value: list[DescriptorConstraintInput], prefix: str) -> Q:
        """A port\'s ``requires``, on the stored descriptors."""
        return descriptor_requires(models.Room, value, prefix)
