from uuid import UUID

from app.db.models import Conversation


def _create_conversation(client, user_id, title):
    response = client.post(
        "/conversations/",
        json={"user_id": str(user_id), "title": title},
    )
    assert response.status_code == 201
    return response.json()


def _create_message(client, conversation_id, role, content):
    response = client.post(
        f"/conversations/{conversation_id}/messages",
        json={"role": role, "content": content},
    )
    assert response.status_code == 201
    return response.json()


def test_conversation_history_survives_switch_and_refresh(commerce_setup):
    client = commerce_setup["client"]
    user_id = commerce_setup["user"].id
    first = _create_conversation(client, user_id, "First meal")
    second = _create_conversation(client, user_id, "Second meal")

    first_user = _create_message(
        client, first["id"], "user", "Find a vegetarian dinner."
    )
    first_assistant = _create_message(
        client, first["id"], "assistant", "I found a dinner option."
    )
    _create_message(client, second["id"], "user", "Show my cart.")

    first_history = client.get(
        f"/conversations/{first['id']}/messages"
    )
    second_history = client.get(
        f"/conversations/{second['id']}/messages"
    )
    refreshed_history = client.get(
        f"/conversations/{first['id']}/messages"
    )

    assert first_history.status_code == 200
    assert second_history.status_code == 200
    assert refreshed_history.status_code == 200
    assert [item["id"] for item in first_history.json()] == [
        first_user["id"],
        first_assistant["id"],
    ]
    assert [item["id"] for item in refreshed_history.json()] == [
        first_user["id"],
        first_assistant["id"],
    ]
    assert all(
        item["conversation_id"] == first["id"]
        for item in first_history.json()
    )
    assert [item["content"] for item in second_history.json()] == [
        "Show my cart."
    ]

    conversations = client.get(f"/conversations/user/{user_id}")
    assert conversations.status_code == 200
    assert {item["id"] for item in conversations.json()} == {
        first["id"],
        second["id"],
    }


def test_conversation_create_and_message_apis_enforce_owner(commerce_setup):
    client = commerce_setup["client"]
    user_id = commerce_setup["user"].id
    other_user_id = commerce_setup["other_user"].id

    rejected_create = client.post(
        "/conversations/",
        json={"user_id": str(other_user_id), "title": "Not mine"},
    )
    assert rejected_create.status_code == 404

    conversation = _create_conversation(client, user_id, "Owned")
    assert UUID(conversation["id"])

    other_conversation = Conversation(
        user_id=other_user_id,
        title="Other user's conversation",
    )
    db = commerce_setup["db"]
    db.add(other_conversation)
    db.commit()

    unauthorized_history = client.get(
        f"/conversations/{other_conversation.id}/messages",
    )
    unauthorized_list = client.get(
        f"/conversations/user/{other_user_id}",
    )
    assert unauthorized_history.status_code == 404
    assert unauthorized_list.status_code == 404
