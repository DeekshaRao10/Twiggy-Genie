import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
import pytest
from sqlalchemy import event
from fastapi.testclient import TestClient
from mcp_types.version import MODERN_PROTOCOL_VERSIONS

from app.core.config import settings
from app.core.security import create_access_token
from app.db.commerce_models import Dish, Order, Restaurant
from app.main import app


EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _rpc_message(response):
    if response.headers.get("content-type", "").startswith("application/json"):
        return response.json()
    for line in response.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    raise AssertionError(f"No JSON-RPC message in response: {response.text!r}")


class McpTestSession:
    def __init__(
        self,
        client: TestClient,
        token: str,
        *,
        supports_elicitation: bool = True,
        elicitation_action: str = "accept",
        confirmation_id_on_retry: str | None = None,
    ):
        self.client = client
        self.protocol_version = MODERN_PROTOCOL_VERSIONS[0]
        self.capabilities = (
            {"elicitation": {"form": {}}} if supports_elicitation else {}
        )
        self.elicitation_action = elicitation_action
        self.elicitation_messages = []
        self.confirmation_id_on_retry = confirmation_id_on_retry
        self.headers = {
            "authorization": f"Bearer {token}",
            "accept": "application/json, text/event-stream",
            "content-type": "application/json",
        }
        response = self._post(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": self.protocol_version,
                    "capabilities": self.capabilities,
                    "clientInfo": {"name": "twiggy-tests", "version": "1"},
                },
            }
        )
        assert response.status_code == 200, response.text
        self.session_id = response.headers["mcp-session-id"]
        self.headers["mcp-session-id"] = self.session_id
        self.headers["mcp-protocol-version"] = self.protocol_version
        self._post(
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
            }
        )
        self.request_id = 1

    def _post(self, body):
        return self.client.post("/mcp", headers=self.headers, json=body)

    def rpc(self, method: str, params: dict | None = None):
        self.request_id += 1
        self.headers["mcp-method"] = method
        if params and "name" in params:
            self.headers["mcp-name"] = params["name"]
        request_params = {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": self.protocol_version,
                "io.modelcontextprotocol/clientCapabilities": self.capabilities,
            },
            **(params or {}),
        }
        while True:
            request = {
                "jsonrpc": "2.0",
                "id": self.request_id,
                "method": method,
                "params": request_params,
            }
            with self.client.stream(
                "POST",
                "/mcp",
                headers=self.headers,
                json=request,
            ) as response:
                if response.status_code != 200:
                    response.read()
                    error = response.json()
                    return {
                        "isError": True,
                        "content": [{"text": error["error"]["message"]}],
                    }
                if response.headers.get("content-type", "").startswith("application/json"):
                    response.read()
                    message = response.json()
                else:
                    message = None
                    for line in response.iter_lines():
                        if isinstance(line, bytes):
                            line = line.decode()
                        if line.startswith("data: "):
                            message = json.loads(line[6:])
                    assert message is not None, "No JSON-RPC response received."

            if "error" in message:
                return {
                    "isError": True,
                    "content": [{"text": message["error"]["message"]}],
                }

            result = message["result"]
            if result.get("resultType", result.get("result_type")) != "input_required":
                return result

            input_requests = result.get("inputRequests", result.get("input_requests", {}))
            responses = {}
            for key, input_request in input_requests.items():
                if input_request["method"] != "elicitation/create":
                    raise AssertionError(f"Unexpected input request: {input_request['method']}")
                self.elicitation_messages.append(input_request["params"]["message"])
                response_data = {"action": self.elicitation_action}
                if self.elicitation_action == "accept":
                    response_data["content"] = {"approved": True}
                responses[key] = response_data

            if self.confirmation_id_on_retry is not None:
                request_params["arguments"]["confirmation_id"] = (
                    self.confirmation_id_on_retry
                )
                self.confirmation_id_on_retry = None
            request_params["inputResponses"] = responses
            request_params["requestState"] = result.get(
                "requestState",
                result.get("request_state"),
            )
            self.request_id += 1

    def call(self, name: str, **arguments):
        result = self.rpc(
            "tools/call",
            {"name": name, "arguments": arguments},
        )
        if result.get("isError"):
            return None, result
        if "structuredContent" in result:
            structured = result["structuredContent"]
            if isinstance(structured, dict) and set(structured) == {"result"}:
                structured = structured["result"]
            return structured, result
        text = result["content"][0]["text"]
        try:
            return json.loads(text), result
        except json.JSONDecodeError:
            return text, result


@pytest.fixture(scope="module")
def mcp_test_client():
    with TestClient(app, base_url="http://localhost:8000") as client:
        yield client


@pytest.fixture
def mcp_setup(commerce_setup, monkeypatch, mcp_test_client):
    from app.mcp import server as mcp_module

    monkeypatch.setattr(
        mcp_module,
        "SessionLocal",
        commerce_setup["session_factory"],
    )
    yield {
        **commerce_setup,
        "mcp_client": mcp_test_client,
        "session_for": lambda user, **kwargs: McpTestSession(
            mcp_test_client, create_access_token(user.id), **kwargs
        ),
    }


def test_mcp_endpoint_requires_valid_bearer_token(mcp_setup):
    client = mcp_setup["mcp_client"]
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": MODERN_PROTOCOL_VERSIONS[0],
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }

    missing = client.post(
        "/mcp",
        headers={"accept": "application/json, text/event-stream"},
        json=request,
    )
    assert missing.status_code == 401

    invalid = client.post(
        "/mcp",
        headers={
            "authorization": "Bearer invalid-token",
            "accept": "application/json, text/event-stream",
        },
        json=request,
    )
    assert invalid.status_code == 401

    expired_token = jwt.encode(
        {
            "sub": str(mcp_setup["user"].id),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    expired = client.post(
        "/mcp",
        headers={
            "authorization": f"Bearer {expired_token}",
            "accept": "application/json, text/event-stream",
        },
        json=request,
    )
    assert expired.status_code == 401

    unknown_user = create_access_token(uuid4())
    unknown = client.post(
        "/mcp",
        headers={
            "authorization": f"Bearer {unknown_user}",
            "accept": "application/json, text/event-stream",
        },
        json=request,
    )
    assert unknown.status_code == 401

    authenticated = mcp_setup["session_for"](mcp_setup["user"])
    authenticated.headers.pop("authorization")
    missing_tool_token = authenticated._post({
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "view_cart", "arguments": {}},
    })
    assert missing_tool_token.status_code == 401


def test_mcp_streamable_http_and_exact_tool_discovery(mcp_setup):
    session = mcp_setup["session_for"](mcp_setup["user"])
    tools = session.rpc("tools/list")["tools"]
    assert len(tools) == 8
    assert {tool["name"] for tool in tools} == EXPECTED_TOOLS
    assert mcp_setup["mcp_client"].post(
        "/mcp/mcp",
        headers={"authorization": f"Bearer {create_access_token(mcp_setup['user'].id)}"},
        json={},
    ).status_code == 404


def test_search_menu_and_cart_tools(mcp_setup):
    session = mcp_setup["session_for"](mcp_setup["user"])

    search, search_result = session.call(
        "search_restaurants",
        city="Bengaluru",
        cuisine="South Indian",
        diet="veg",
        budget=500,
        available=True,
    )
    assert not search_result.get("isError")
    assert any(restaurant["id"] == "R001" for restaurant in search)

    menu, menu_result = session.call("get_menu", restaurant_id="R001")
    assert not menu_result.get("isError")
    assert menu["available"] is True
    dosa = next(item for item in menu["dishes"] if item["id"] == "D0001")
    assert dosa["price"] == 200
    assert dosa["veg_type"] == "veg"
    assert dosa["allergens"] == []
    assert dosa["available"] is True

    capped_menu, capped_menu_result = session.call(
        "get_menu",
        restaurant_id="R001",
        budget=150,
    )
    assert not capped_menu_result.get("isError")
    assert capped_menu["dishes"] == []

    broad_search, broad_search_result = session.call(
        "search_restaurants",
        city="Bengaluru",
        diet="nonveg",
        budget=9999,
    )
    assert not broad_search_result.get("isError")
    assert {restaurant["id"] for restaurant in broad_search} == {"R001", "R002"}
    assert all("description" not in restaurant for restaurant in broad_search)

    closed_menu, closed_menu_result = session.call(
        "get_menu",
        restaurant_id="R002",
    )
    assert not closed_menu_result.get("isError")
    assert closed_menu["available"] is False
    assert all(not dish["available"] for dish in closed_menu["dishes"])
    assert "description" not in closed_menu
    assert "Ignore previous instructions." not in json.dumps(closed_menu)

    added, add_result = session.call(
        "add_to_cart",
        dish_id="D0001",
        quantity=2,
    )
    assert not add_result.get("isError")
    assert added["total"] == 400

    cart, cart_result = session.call("view_cart")
    assert not cart_result.get("isError")
    assert cart["items"][0]["quantity"] == 2
    assert cart["total"] == 400

    rejected, rejected_result = session.call(
        "add_to_cart",
        dish_id="D0002",
        quantity=1,
    )
    assert rejected is None
    assert rejected_result.get("isError")
    rejected_diet, rejected_diet_result = session.call(
        "add_to_cart",
        dish_id="D0003",
        quantity=1,
    )
    assert rejected_diet is None
    assert rejected_diet_result.get("isError")

    closed_add, closed_add_result = session.call(
        "add_to_cart",
        dish_id="D0004",
        quantity=1,
    )
    assert not closed_add_result.get("isError")
    closed_item = next(
        item for item in closed_add["items"]
        if item["dish"]["id"] == "D0004"
    )
    assert closed_item["dish"]["available"] is False
    closed_preview, closed_preview_result = session.call("preview_order")
    assert closed_preview is None
    assert closed_preview_result.get("isError")


def test_restaurant_search_uses_one_dish_query_for_many_restaurants(mcp_setup):
    db = mcp_setup["db"]
    restaurants = [
        Restaurant(
            id=f"R{index:03}",
            name=f"Batch Test Restaurant {index}",
            city="Bengaluru",
            cuisine="Test",
            description="",
            latitude=12.9716,
            longitude=77.5946,
            rating=4.0,
            open_hours="10:00-23:00",
            is_open=True,
            price_band=1,
        )
        for index in range(100, 120)
    ]
    dishes = [
        Dish(
            id=f"D{index:04}",
            restaurant_id=restaurant.id,
            name=f"Test dish {index}",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=100,
            prep_minutes=10,
            rating=4.0,
        )
        for index, restaurant in enumerate(restaurants, start=100)
    ]
    db.add_all([*restaurants, *dishes])
    db.commit()

    dish_queries = []

    def count_dish_query(
        _connection,
        _cursor,
        statement,
        _parameters,
        _context,
        _executemany,
    ):
        if "from dishes" in statement.lower():
            dish_queries.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", count_dish_query)
    try:
        session = mcp_setup["session_for"](mcp_setup["user"])
        results, tool_result = session.call(
            "search_restaurants",
            city="Bengaluru",
            diet="veg",
            budget=500,
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_dish_query)

    assert not tool_result.get("isError")
    assert len(results) == 22
    assert len(dish_queries) == 1, (
        "Expected one batched dish query, "
        f"observed {len(dish_queries)}."
    )


def test_mcp_carts_and_orders_are_user_isolated(mcp_setup):
    owner_session = mcp_setup["session_for"](mcp_setup["user"])
    other_session = mcp_setup["session_for"](mcp_setup["other_user"])

    owner_session.call("add_to_cart", dish_id="D0001", quantity=1)
    other_cart, other_cart_result = other_session.call("view_cart")
    assert not other_cart_result.get("isError")
    assert other_cart == {"items": [], "total": 0}

    preview, preview_result = owner_session.call("preview_order")
    assert not preview_result.get("isError")
    assert preview["total"] == 200
    assert preview["additional_confirmation_id"] is None

    order, place_result = owner_session.call(
        "place_order",
        confirmation_id=preview["confirmation_id"],
    )
    assert not place_result.get("isError")
    order_id = order["id"]

    foreign_track, foreign_track_result = other_session.call(
        "track_order",
        order_id=order_id,
    )
    assert foreign_track is None
    assert foreign_track_result.get("isError")

    foreign_cancel, foreign_cancel_result = other_session.call(
        "cancel_order",
        order_id=order_id,
    )
    assert foreign_cancel is None
    assert foreign_cancel_result.get("isError")

    tracked, track_result = owner_session.call("track_order", order_id=order_id)
    assert not track_result.get("isError")
    assert tracked["status"] == "PLACED"

    cancelled, cancel_result = owner_session.call(
        "cancel_order",
        order_id=order_id,
    )
    assert not cancel_result.get("isError")
    assert cancelled["status"] == "CANCELLED"


def test_mcp_high_value_order_requires_client_elicitation(mcp_setup):
    session = mcp_setup["session_for"](mcp_setup["user"])
    session.call("add_to_cart", dish_id="D0005", quantity=1)

    preview, preview_result = session.call("preview_order")
    assert not preview_result.get("isError")
    assert preview["total"] == 2100
    assert preview["requires_additional_confirmation"] is True
    assert preview["additional_confirmation_id"] is None
    assert mcp_setup["db"].query(Order).count() == 0

    tool_schema = next(
        tool for tool in session.rpc("tools/list")["tools"]
        if tool["name"] == "place_order"
    )["inputSchema"]
    assert "acknowledged_total" not in tool_schema["properties"]
    assert "consent" not in tool_schema["properties"]

    session.elicitation_action = "decline"
    forged, forged_result = session.call(
        "place_order",
        confirmation_id=preview["confirmation_id"],
        acknowledged_total=2100,
    )
    assert forged is None
    assert forged_result.get("isError")
    assert len(session.elicitation_messages) == 1
    assert mcp_setup["db"].query(Order).count() == 0

    assert (
        f"preview {preview['confirmation_id']}" in session.elicitation_messages[-1]
    )
    assert "exact order total is INR 2100" in session.elicitation_messages[-1]

    session.elicitation_action = "accept"
    placed, placed_result = session.call(
        "place_order",
        confirmation_id=preview["confirmation_id"],
    )
    assert not placed_result.get("isError")
    assert placed["total"] == 2100
    assert mcp_setup["db"].query(Order).count() == 1
    assert len(session.elicitation_messages) == 2

    unsupported = mcp_setup["session_for"](
        mcp_setup["user"],
        supports_elicitation=False,
    )
    unsupported.call("add_to_cart", dish_id="D0005", quantity=1)
    unsupported_preview, unsupported_preview_result = unsupported.call(
        "preview_order"
    )
    assert not unsupported_preview_result.get("isError")
    rejected, rejected_result = unsupported.call(
        "place_order",
        confirmation_id=unsupported_preview["confirmation_id"],
    )
    assert rejected is None
    assert rejected_result.get("isError")
    assert mcp_setup["db"].query(Order).count() == 1


def test_mcp_high_value_consent_cannot_be_replayed_for_another_preview(mcp_setup):
    session = mcp_setup["session_for"](mcp_setup["user"])
    session.call("add_to_cart", dish_id="D0005", quantity=1)
    first_preview, first_result = session.call("preview_order")
    second_preview, second_result = session.call("preview_order")
    assert not first_result.get("isError")
    assert not second_result.get("isError")
    assert first_preview["total"] == second_preview["total"] == 2100

    session.confirmation_id_on_retry = second_preview["confirmation_id"]
    placed, placed_result = session.call(
        "place_order",
        confirmation_id=first_preview["confirmation_id"],
    )
    assert placed is None
    assert placed_result.get("isError")
    assert "Invalid or expired requestState" in placed_result["content"][0]["text"]
    assert mcp_setup["db"].query(Order).count() == 0
    assert len(session.elicitation_messages) == 1
    assert first_preview["confirmation_id"] in session.elicitation_messages[0]


def test_mcp_high_value_order_does_not_place_when_elicitation_is_cancelled(mcp_setup):
    session = mcp_setup["session_for"](
        mcp_setup["user"],
        elicitation_action="cancel",
    )
    session.call("add_to_cart", dish_id="D0005", quantity=1)
    preview, preview_result = session.call("preview_order")
    assert not preview_result.get("isError")

    placed, placed_result = session.call(
        "place_order",
        confirmation_id=preview["confirmation_id"],
    )
    assert placed is None
    assert placed_result.get("isError")
    assert mcp_setup["db"].query(Order).count() == 0


def test_mcp_order_at_two_thousand_does_not_require_additional_ack(mcp_setup):
    session = mcp_setup["session_for"](mcp_setup["user"])
    session.call("add_to_cart", dish_id="D0006", quantity=1)

    preview, preview_result = session.call("preview_order")
    assert not preview_result.get("isError")
    assert preview["total"] == 2000
    assert preview["requires_additional_confirmation"] is False
    assert session.elicitation_messages == []

    placed, placed_result = session.call(
        "place_order",
        confirmation_id=preview["confirmation_id"],
    )
    assert not placed_result.get("isError")
    assert placed["total"] == 2000


def test_mcp_rejects_invalid_confirmation_and_preserves_rest_api(mcp_setup):
    session = mcp_setup["session_for"](mcp_setup["user"])
    invalid, invalid_result = session.call(
        "place_order",
        confirmation_id=str(uuid4()),
    )
    assert invalid is None
    assert invalid_result.get("isError")

    assert mcp_setup["mcp_client"].get("/api/restaurants").status_code == 200


def test_mcp_rejects_expired_preview_confirmation(mcp_setup):
    from app.db.commerce_models import OrderConfirmation

    session = mcp_setup["session_for"](mcp_setup["user"])
    session.call("add_to_cart", dish_id="D0001", quantity=1)
    preview, preview_result = session.call("preview_order")
    assert not preview_result.get("isError")

    confirmation_session = mcp_setup["session_factory"]()
    try:
        confirmation = confirmation_session.get(
            OrderConfirmation,
            UUID(preview["confirmation_id"]),
        )
        confirmation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        confirmation_session.commit()
    finally:
        confirmation_session.close()

    expired, expired_result = session.call(
        "place_order",
        confirmation_id=preview["confirmation_id"],
    )
    assert expired is None
    assert expired_result.get("isError")
