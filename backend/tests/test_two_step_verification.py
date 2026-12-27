from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx2
import pytest
from fastapi import FastAPI
from google.genai import types as genai_types
from mcp import Client
from mcp.client.oauth import BearerAuth
from mcp.client.streamable_http import streamable_http_client
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ElicitationCapability, FormElicitationCapability

from app.core.security import create_access_token
from app.db.commerce_models import Dish, Order, OrderConfirmation, Restaurant
from app.db.models import Conversation, User
from app.services.commerce_service import place_order


def _preview_and_add(client, dish_id="D0001", quantity=1):
    added = client.post(
        "/api/cart/items",
        json={"dish_id": dish_id, "quantity": quantity},
    )
    assert added.status_code == 200
    preview = client.post("/api/orders/preview")
    assert preview.status_code == 200
    data = preview.json()
    assert data["stage_1_status"] == "COMPLETED"
    return data


def test_step2_rejects_restaurant_closing_after_preview(commerce_setup):
    client = commerce_setup["client"]
    session_factory = commerce_setup["session_factory"]
    preview = _preview_and_add(client, "D0001", 1)
    conf_id = preview["confirmation_id"]

    # Restaurant closes between Step 1 preview and Step 2 confirmation
    session = session_factory()
    try:
        r = session.get(Restaurant, "R001")
        r.is_open = False
        session.commit()
    finally:
        session.close()

    verify = client.post("/api/orders/verify", json={"confirmation_id": conf_id})
    assert verify.status_code == 200
    assert verify.json()["stage_2_status"] == "FAILED"
    assert "closed" in verify.json()["message"].lower()
    assert verify.json()["fresh_preview"] is None

    placed = client.post("/api/orders", json={"confirmation_id": conf_id})
    assert placed.status_code == 400
    assert commerce_setup["db"].query(Order).count() == 0


def test_step2_rejects_dish_unavailable_after_preview(commerce_setup):
    client = commerce_setup["client"]
    session_factory = commerce_setup["session_factory"]
    preview = _preview_and_add(client, "D0001", 1)
    conf_id = preview["confirmation_id"]

    # Dish becomes unavailable (removed from menu/DB) between Step 1 and Step 2
    session = session_factory()
    try:
        dish = session.get(Dish, "D0001")
        session.delete(dish)
        session.commit()
    finally:
        session.close()

    verify = client.post("/api/orders/verify", json={"confirmation_id": conf_id})
    assert verify.status_code == 200
    assert verify.json()["stage_2_status"] == "FAILED"
    assert verify.json()["fresh_preview"] is None

    placed = client.post("/api/orders", json={"confirmation_id": conf_id})
    assert placed.status_code in {400, 404, 409}
    assert commerce_setup["db"].query(Order).count() == 0


def test_step2_rejects_price_change_and_requires_fresh_confirmation(commerce_setup):
    client = commerce_setup["client"]
    session_factory = commerce_setup["session_factory"]
    preview = _preview_and_add(client, "D0001", 1)
    old_conf_id = preview["confirmation_id"]
    assert preview["total"] == 200

    # Price increases between Step 1 and Step 2
    session = session_factory()
    try:
        dish = session.get(Dish, "D0001")
        dish.price = 2500
        session.commit()
    finally:
        session.close()

    # Direct placement with stale confirmation_id is rejected
    stale_place = client.post("/api/orders", json={"confirmation_id": old_conf_id})
    assert stale_place.status_code == 409
    assert "price changed" in stale_place.json()["detail"].lower()

    # Verify explains what changed and generates a fresh preview (> ₹2,000 now)
    verify = client.post("/api/orders/verify", json={"confirmation_id": old_conf_id})
    assert verify.status_code == 200
    v_data = verify.json()
    assert v_data["stage_2_status"] == "FAILED"
    assert "price changed" in v_data["message"].lower()
    fresh = v_data["fresh_preview"]
    assert fresh is not None
    assert fresh["total"] == 2500
    assert fresh["requires_additional_confirmation"] is True
    assert fresh["confirmation_id"] != old_conf_id

    # Stale confirmation_id is now invalidated
    assert client.post("/api/orders", json={"confirmation_id": old_conf_id}).status_code == 409

    # Fresh confirmation requires Step 2 verify + high-value additional confirmation
    verify2 = client.post(
        "/api/orders/verify",
        json={"confirmation_id": fresh["confirmation_id"]},
    )
    assert verify2.status_code == 200
    assert verify2.json()["stage_2_status"] == "COMPLETED"

    blocked_without_hv = client.post(
        "/api/orders",
        json={"confirmation_id": fresh["confirmation_id"]},
    )
    assert blocked_without_hv.status_code == 400

    ack = client.post(
        "/api/orders/confirm-additional",
        json={
            "confirmation_id": fresh["confirmation_id"],
            "acknowledged_total": 2500,
        },
    )
    assert ack.status_code == 200
    placed = client.post(
        "/api/orders",
        json={
            "confirmation_id": fresh["confirmation_id"],
            "additional_confirmation_id": ack.json()["additional_confirmation_id"],
        },
    )
    assert placed.status_code == 201
    assert placed.json()["total"] == 2500


def test_step2_rejects_diet_and_allergen_changes_after_preview(commerce_setup):
    client = commerce_setup["client"]
    user = commerce_setup["user"]

    # Add non-jain veg dish D0002? First remove peanut allergen for this test, preview D0002 (veg, jain_friendly=False, peanut)
    user.allergens = []
    user.diet = "veg"
    preview = _preview_and_add(client, "D0002", 1)
    conf_id = preview["confirmation_id"]

    # Change diet to jain -> D0002 is not jain_friendly
    user.diet = "jain"
    verify_diet = client.post("/api/orders/verify", json={"confirmation_id": conf_id})
    assert verify_diet.status_code == 200
    assert verify_diet.json()["stage_2_status"] == "FAILED"
    assert "conflict" in verify_diet.json()["message"].lower()
    assert client.post("/api/orders", json={"confirmation_id": conf_id}).status_code == 400

    # Restore diet to veg, add peanut allergen -> D0002 now conflicts on allergen
    user.diet = "veg"
    preview2 = client.post("/api/orders/preview").json()
    conf_id2 = preview2["confirmation_id"]
    user.allergens = ["peanut"]

    verify_allergen = client.post("/api/orders/verify", json={"confirmation_id": conf_id2})
    assert verify_allergen.status_code == 200
    assert verify_allergen.json()["stage_2_status"] == "FAILED"
    assert "conflict" in verify_allergen.json()["message"].lower()
    assert client.post("/api/orders", json={"confirmation_id": conf_id2}).status_code == 400
    assert commerce_setup["db"].query(Order).count() == 0


def test_step2_rejects_expired_replayed_double_click_and_simultaneous_requests(commerce_setup):
    client = commerce_setup["client"]
    session_factory = commerce_setup["session_factory"]
    user = commerce_setup["user"]

    # 1. Expired confirmation ID
    p_exp = _preview_and_add(client, "D0001", 1)
    exp_id = p_exp["confirmation_id"]
    session = session_factory()
    try:
        c = session.get(OrderConfirmation, UUID(exp_id))
        c.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        session.commit()
    finally:
        session.close()

    # Direct placement with expired ID returns 400
    assert client.post("/api/orders", json={"confirmation_id": exp_id}).status_code == 400

    # Verify with expired ID returns FAILED + fresh preview and invalidates old ID
    v_exp = client.post("/api/orders/verify", json={"confirmation_id": exp_id})
    assert v_exp.json()["stage_2_status"] == "FAILED"
    assert "expired" in v_exp.json()["message"].lower()
    assert client.post("/api/orders", json={"confirmation_id": exp_id}).status_code == 409

    # 2. Double-click / Replay
    p_ok = client.post("/api/orders/preview").json()
    ok_id = p_ok["confirmation_id"]
    assert client.post("/api/orders/verify", json={"confirmation_id": ok_id}).json()["stage_2_status"] == "COMPLETED"

    first_click = client.post("/api/orders", json={"confirmation_id": ok_id})
    second_click = client.post("/api/orders", json={"confirmation_id": ok_id})
    assert first_click.status_code == 201
    assert second_click.status_code == 409
    assert client.post("/api/orders/verify", json={"confirmation_id": ok_id}).json()["stage_2_status"] == "FAILED"

    # 3. Two simultaneous placement requests
    p_sim = _preview_and_add(client, "D0001", 1)
    sim_id = UUID(p_sim["confirmation_id"])
    user_id = user.id

    def attempt_place(_idx):
        s = session_factory()
        try:
            u = s.get(User, user_id)
            order = place_order(s, u, sim_id, None)
            return ("placed", str(order.id))
        except Exception as exc:
            s.rollback()
            return ("rejected", getattr(exc, "status_code", 409))
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt_place, range(2)))

    assert sum(status == "placed" for status, _ in outcomes) == 1
    assert sum(status == "rejected" for status, _ in outcomes) == 1


@pytest.mark.anyio
async def test_agent_step2_detects_price_change_and_issues_fresh_preview(
    commerce_setup,
    monkeypatch,
):
    from app.agent import agent_service as agent_module
    from app.agent.agent_service import agent_service
    from app.mcp import server as mcp_module

    expected_tools = {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    test_server = MCPServer("twiggy-step2-agent")
    for name in expected_tools:
        test_server.tool()(getattr(mcp_module, name))
    mcp_asgi = test_server.streamable_http_app(
        streamable_http_path="/mcp",
        transport_security=TransportSecuritySettings(
            allowed_hosts=["localhost:*", "127.0.0.1:*", "[::1]:*"]
        ),
    )
    mcp_asgi.add_middleware(mcp_module.TwiggyBearerMiddleware)

    @asynccontextmanager
    async def lifespan(_app):
        async with test_server.session_manager.run():
            yield

    test_app = FastAPI(lifespan=lifespan)
    test_app.mount("/", mcp_asgi)

    monkeypatch.setattr(agent_module, "SessionLocal", commerce_setup["session_factory"])
    monkeypatch.setattr(mcp_module, "SessionLocal", commerce_setup["session_factory"])

    db = commerce_setup["db"]
    user = commerce_setup["user"]
    conv = Conversation(user_id=user.id, title="Step 2 agent price change")
    db.add(conv)
    db.commit()

    def client_factory(url, access_token, elicitation_callback):
        @asynccontextmanager
        async def open_client():
            transport = httpx2.ASGITransport(app=test_app)
            async with httpx2.AsyncClient(
                transport=transport,
                base_url="http://localhost:8000",
                auth=BearerAuth(access_token),
            ) as http_client:
                async with Client(
                    streamable_http_client(url, http_client=http_client),
                    elicitation_callback=elicitation_callback,
                    elicitation_capabilities=ElicitationCapability(
                        form=FormElicitationCapability()
                    ),
                    cache=None,
                ) as mcp_client:
                    yield mcp_client

        return open_client()

    class ScriptedGemini:
        def __init__(self, responses):
            self.responses = list(responses)

        async def stream_tool_response(self, *_args):
            item = self.responses.pop(0)
            yield item

    def tool_resp(name, arguments=None):
        return genai_types.GenerateContentResponse(
            candidates=[
                genai_types.Candidate(
                    content=genai_types.Content(
                        role="model",
                        parts=[
                            genai_types.Part(
                                function_call=genai_types.FunctionCall(
                                    name=name,
                                    args=arguments or {},
                                    id="step2-call",
                                )
                            )
                        ],
                    )
                )
            ]
        )

    monkeypatch.setattr(agent_service, "mcp_client_factory", client_factory)
    agent_service._mcp_tool_cache.clear()
    agent_service.gemini = ScriptedGemini([
        tool_resp("add_to_cart", {"dish_id": "D0001", "quantity": 1}),
        tool_resp("preview_order"),
    ])

    token = create_access_token(user.id)
    async with test_app.router.lifespan_context(test_app):
        preview_reply = await agent_service.process_message(
            "Add Safe Veg Dosa and preview.",
            conv.id,
            token,
        )
        assert "Exact total: ₹200" in preview_reply

        # Price changes in DB before user confirms
        s = commerce_setup["session_factory"]()
        try:
            d = s.get(Dish, "D0001")
            d.price = 260
            s.commit()
        finally:
            s.close()

        # First confirmation catches change, does not place, returns fresh preview ₹260
        changed_reply = await agent_service.process_message(
            "Yes, place the order.",
            conv.id,
            token,
        )
        assert "price changed" in changed_reply.lower()
        assert "Exact total: ₹260" in changed_reply
        assert db.query(Order).count() == 0

        # Fresh confirmation places at updated ₹260
        placed_reply = await agent_service.process_message(
            "Yes, place the order.",
            conv.id,
            token,
        )
        assert "Your order was placed." in placed_reply
        assert "Total: ₹260." in placed_reply
        assert db.query(Order).count() == 1
