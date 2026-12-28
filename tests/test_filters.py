"""Tests for the new strawberry-django ``filter_type`` / ``order_type`` API on
the kammer Room and Message types (see ``kammer/filters.py``)."""

import datetime
from typing import TypedDict

import pytest
from asgiref.sync import sync_to_async
from authentikate.models import Client, Organization, User
from django.utils import timezone

from kammer import models
from tests.support import AExecute


class Seeded(TypedDict):
    """Two rooms of ``static_org``, an agent, a structure and three messages."""

    org: Organization
    room: models.Room
    other_room: models.Room
    agent: models.Agent
    structure: models.Structure
    messages: list[models.Message]


@sync_to_async
def seed() -> Seeded:
    """Create a room with three messages whose ``created_at`` is strictly
    increasing, plus a structure the room is "talking about"."""
    org = Organization.objects.get(identifier="static_issuer#static_org")
    user = User.objects.get(sub="1", iss="static_issuer")
    client = Client.objects.get(client_id="oinsoins")

    structure = models.Structure.objects.create(identifier="some/structure", object=42)

    room = models.Room.objects.for_write().create(
        title="Weather room", organization=org, creator=user
    )
    room.contextual_structures.add(structure)

    other_room = models.Room.objects.for_write().create(
        title="Cooking room", organization=org, creator=user
    )

    agent = models.Agent.objects.for_write().create(room=room, client=client, user=user)

    base = timezone.now()
    texts = ["hello world", "goodbye world", "hello again"]
    messages = []
    for i, text in enumerate(texts):
        message = models.Message.objects.for_write().create(
            room=room, agent=agent, text=text
        )
        # auto_now_add fixes created_at on insert; overwrite it so ordering is
        # deterministic regardless of how fast the inserts ran.
        models.Message.objects.for_write().filter(id=message.id).update(
            created_at=base + datetime.timedelta(seconds=i)
        )
        messages.append(message)

    return {
        "org": org,
        "room": room,
        "other_room": other_room,
        "agent": agent,
        "structure": structure,
        "messages": messages,
    }


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_message_filter_search(aexecute: AExecute) -> None:
    """``search`` filters messages by a case-insensitive substring of ``text``."""
    await seed()

    query = """
        query Messages($filters: MessageFilter) {
            messages(filters: $filters) {
                id
                text
            }
        }
    """

    result = await aexecute(query, {"filters": {"search": "hello"}})

    assert result.data, result.errors
    texts = {m["text"] for m in result.data["messages"]}
    assert texts == {"hello world", "hello again"}


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_message_filter_ids(aexecute: AExecute) -> None:
    """``ids`` restricts messages to the given primary keys."""
    data = await seed()
    wanted = [data["messages"][0], data["messages"][2]]

    query = """
        query Messages($filters: MessageFilter) {
            messages(filters: $filters) {
                id
            }
        }
    """

    result = await aexecute(query, {"filters": {"ids": [str(m.id) for m in wanted]}})

    assert result.data, result.errors
    returned = {m["id"] for m in result.data["messages"]}
    assert returned == {str(m.id) for m in wanted}


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_message_order_created_at(aexecute: AExecute) -> None:
    """``ordering`` exposes the ``order_type`` and sorts by ``created_at``."""
    data = await seed()
    ids_in_creation_order = [str(m.id) for m in data["messages"]]

    query = """
        query Messages($ordering: [MessageOrder!]) {
            messages(ordering: $ordering) {
                id
            }
        }
    """

    asc = await aexecute(query, {"ordering": [{"createdAt": "ASC"}]})
    assert asc.data, asc.errors
    assert [m["id"] for m in asc.data["messages"]] == ids_in_creation_order

    desc = await aexecute(query, {"ordering": [{"createdAt": "DESC"}]})
    assert desc.data, desc.errors
    assert [m["id"] for m in desc.data["messages"]] == list(
        reversed(ids_in_creation_order)
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_message_filter_and_order_combined(aexecute: AExecute) -> None:
    """Filtering and ordering compose in a single query."""
    await seed()

    query = """
        query Messages($filters: MessageFilter, $ordering: [MessageOrder!]) {
            messages(filters: $filters, ordering: $ordering) {
                text
            }
        }
    """

    result = await aexecute(
        query,
        {"filters": {"search": "hello"}, "ordering": [{"createdAt": "DESC"}]},
    )

    assert result.data, result.errors
    assert [m["text"] for m in result.data["messages"]] == [
        "hello again",
        "hello world",
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_room_order_title(aexecute: AExecute) -> None:
    """``ordering`` is now exposed on the Room type and sorts by ``title``."""
    await seed()  # creates "Weather room" and "Cooking room"

    query = """
        query Rooms($ordering: [RoomOrder!]) {
            rooms(ordering: $ordering) {
                title
            }
        }
    """

    asc = await aexecute(query, {"ordering": [{"title": "ASC"}]})
    assert asc.data, asc.errors
    assert [r["title"] for r in asc.data["rooms"]] == ["Cooking room", "Weather room"]

    desc = await aexecute(query, {"ordering": [{"title": "DESC"}]})
    assert desc.data, desc.errors
    assert [r["title"] for r in desc.data["rooms"]] == ["Weather room", "Cooking room"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_room_filter_search(aexecute: AExecute) -> None:
    """``search`` filters rooms by a case-insensitive substring of ``title``."""
    await seed()

    query = """
        query Rooms($filters: RoomFilter) {
            rooms(filters: $filters) {
                title
            }
        }
    """

    result = await aexecute(query, {"filters": {"search": "weather"}})

    assert result.data, result.errors
    assert [r["title"] for r in result.data["rooms"]] == ["Weather room"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_room_filter_ids(aexecute: AExecute) -> None:
    """``ids`` restricts rooms to the given primary keys."""
    data = await seed()

    query = """
        query Rooms($filters: RoomFilter) {
            rooms(filters: $filters) {
                id
            }
        }
    """

    result = await aexecute(query, {"filters": {"ids": [str(data["room"].id)]}})

    assert result.data, result.errors
    assert [r["id"] for r in result.data["rooms"]] == [str(data["room"].id)]


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_room_filter_talking_about(aexecute: AExecute) -> None:
    """``talkingAbout`` keeps only rooms whose contextual structures match the
    given identifier/object, returning none when the structure is unknown."""
    await seed()

    query = """
        query Rooms($filters: RoomFilter) {
            rooms(filters: $filters) {
                id
                title
            }
        }
    """

    match = await aexecute(
        query,
        {"filters": {"talkingAbout": {"identifier": "some/structure", "object": 42}}},
    )
    assert match.data, match.errors
    assert [r["title"] for r in match.data["rooms"]] == ["Weather room"]

    miss = await aexecute(
        query,
        {"filters": {"talkingAbout": {"identifier": "unknown", "object": 1}}},
    )
    assert miss.data is not None, miss.errors
    assert miss.data["rooms"] == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_room_filter_mine(aexecute: AExecute) -> None:
    """``mine`` tells the rooms the caller opened from those of others."""
    data = await seed()
    other = await User.objects.acreate(sub="99", iss="static_issuer", username="other")
    await (
        models.Room.objects.for_write()
        .filter(pk=data["other_room"].pk)
        .aupdate(creator=other)
    )

    for mine, title in ((True, "Weather room"), (False, "Cooking room")):
        result = await aexecute(
            "query Q($m: Boolean) { rooms(filters: {mine: $m}) { title } }",
            {"m": mine},
        )
        assert result.data, result.errors
        assert [r["title"] for r in result.data["rooms"]] == [title]


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_room_reads_back_what_it_talks_about(aexecute: AExecute) -> None:
    """``Room.talkingAbout`` reads the structures ``createRoom``/``talkingAbout`` write and filter on."""
    await seed()

    result = await aexecute(
        "query { rooms(ordering: [{ title: ASC }]) { title talkingAbout { identifier object } } }"
    )

    assert result.data, result.errors
    assert result.data["rooms"] == [
        {"title": "Cooking room", "talkingAbout": []},
        {
            "title": "Weather room",
            "talkingAbout": [{"identifier": "some/structure", "object": 42}],
        },
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_rooms_order_by_their_latest_message(aexecute: AExecute) -> None:
    """``lastMessageAt`` sorts by the newest message, falling back to creation; ``lastActivity`` is the same time.

    The room with messages was created first, but its last message is newer than
    the empty room's creation, so it lists first; the empty room's activity is
    its creation.
    """
    data = await seed()

    @sync_to_async
    def age_the_rooms() -> None:
        models.Room.objects.for_write().filter(id=data["room"].id).update(
            created_at=timezone.now() - datetime.timedelta(days=10)
        )
        models.Room.objects.for_write().filter(id=data["other_room"].id).update(
            created_at=timezone.now() - datetime.timedelta(days=1)
        )
        newest = (
            models.Message.objects.for_write()
            .filter(room=data["room"])
            .order_by("-created_at")
            .first()
        )
        empty = models.Room.objects.for_write().get(id=data["other_room"].id)
        return newest.created_at, empty.created_at

    newest_message, empty_created = await age_the_rooms()

    result = await aexecute(
        "query { rooms(ordering: [{ lastMessageAt: DESC }]) { title lastActivity } }"
    )

    assert result.data, result.errors
    assert [row["title"] for row in result.data["rooms"]] == [
        "Weather room",
        "Cooking room",
    ]
    activity = {
        row["title"]: datetime.datetime.fromisoformat(row["lastActivity"])
        for row in result.data["rooms"]
    }
    assert activity == {"Weather room": newest_message, "Cooking room": empty_created}

    oldest_first = await aexecute(
        "query { rooms(ordering: [{ lastMessageAt: ASC }]) { title } }"
    )
    assert oldest_first.data is not None
    assert [row["title"] for row in oldest_first.data["rooms"]] == [
        "Cooking room",
        "Weather room",
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_rooms_count_their_messages(aexecute: AExecute) -> None:
    """``messageCount`` counts a room's messages in the list and on a single room, so a card need not fetch them."""
    data = await seed()

    listed = await aexecute(
        "query { rooms(ordering: [{ title: ASC }]) { title messageCount } }"
    )
    assert listed.data, listed.errors
    assert listed.data["rooms"] == [
        {"title": "Cooking room", "messageCount": 0},
        {"title": "Weather room", "messageCount": 3},
    ]

    single = await aexecute(
        "query ($id: ID!) { room(id: $id) { messageCount } }",
        {"id": str(data["room"].id)},
    )
    assert single.data, single.errors
    assert single.data["room"]["messageCount"] == 3
