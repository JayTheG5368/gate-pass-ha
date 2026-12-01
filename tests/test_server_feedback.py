"""Verify feedback, permissions, accounting, and shared hardware over HTTP."""

import asyncio
from types import SimpleNamespace

import pytest
from aiohttp.test_utils import TestClient, TestServer

from custom_components.gate_pass import feedback
from custom_components.gate_pass.const import (
    CONF_ENTITY_ID,
    CONF_FEEDBACK_GOAL,
    EVENT_PASS_ATTEMPTED,
    EVENT_PASS_USED,
)
from custom_components.gate_pass.pass_manager import PassManager
from custom_components.gate_pass.server import GuestServer

from .feedback_helpers import CLOSED, MOTION, OPEN, FeedbackGate
from .test_server_http import SnapshotStorage, create
from .test_server_http import guest as guest  # noqa: PLC0414


async def start(guest, url, body=None):
    response = await guest.client.post(url + "/open", json=body or {})
    assert response.status == 202
    operation_id = (await response.json())["operation_id"]
    return operation_id


async def finish(guest, url, operation_id):
    await asyncio.wait_for(guest.server._operations[operation_id].task, 2)
    response = await guest.client.get(url + "/result/" + operation_id)
    return response.status, await response.json()


async def test_fast_motion_during_service_is_confirmed_and_recorded_once(guest):
    gate = FeedbackGate(guest)
    guest.hass.services.async_call.side_effect = lambda *a, **k: gate.change(
        MOTION, "on"
    )
    record, url, _ = await create(guest)
    operation_id = await start(
        guest, url, {"entity_id": "button.attacker", "feedback_goal": "closed"}
    )
    status, data = await finish(guest, url, operation_id)
    assert status == 200
    assert data == {
        "success": True,
        "outcome": "motion_confirmed",
        "confirmed": True,
        "completed": True,
        "consumed": True,
        "message": "Torbewegung bestätigt.",
        "remaining_uses": 0,
    }
    assert gate.listeners == []
    assert guest.server._busy_resources == set()
    guest.hass.services.async_call.assert_awaited_once_with(
        "button", "press", {"entity_id": "button.garage"}, blocking=True
    )
    activity = (await guest.manager.async_list_activity())[0]
    assert activity["event_type"] == "used"
    assert activity["confirmed"] and activity["completed"]
    events = [data for kind, data in gate.events if kind == EVENT_PASS_USED]
    assert len(events) == 1 and events[0]["use_count"] == 1
    assert events[0]["confirmed"] and events[0]["completed"]
    # Polling the consumed pass remains authenticated and cannot dispatch again.
    assert (await guest.client.get(url + "/result/" + operation_id)).status == 200
    assert (await guest.client.post(url + "/open", json={})).status == 401
    assert guest.storage.data["passes"][0]["pass_id"] == record["pass_id"]


async def test_no_motion_consumes_an_unconfirmed_attempt_without_success_event(guest):
    gate = FeedbackGate(guest)
    _, url, _ = await create(guest)
    operation_id = await start(guest, url)
    _, data = await finish(guest, url, operation_id)
    assert data["outcome"] == "movement_unconfirmed"
    assert not data["success"] and not data["confirmed"] and not data["completed"]
    assert data["consumed"] and data["remaining_uses"] == 0
    assert guest.storage.data["passes"][0]["last_used_at"] is None
    activity = (await guest.manager.async_list_activity())[0]
    assert activity["event_type"] == "unconfirmed"
    assert activity["use_count"] == 1
    assert [kind for kind, _ in gate.events] == [EVENT_PASS_ATTEMPTED]
    assert gate.listeners == [] and not guest.server._busy_resources


async def test_motion_without_target_preserves_partial_confirmation(guest):
    gate = FeedbackGate(guest, goal="open")
    guest.hass.services.async_call.side_effect = lambda *a, **k: gate.change(
        MOTION, "on"
    )
    _, url, _ = await create(guest)
    operation_id = await start(guest, url)
    response = await guest.client.get(url + "/result/" + operation_id)
    pending = await response.json()
    assert response.status == 202 and pending["confirmed"]
    assert "Torbewegung bestätigt" in pending["message"]
    _, data = await finish(guest, url, operation_id)
    assert data["outcome"] == "target_unconfirmed"
    assert data["confirmed"] and not data["completed"] and not data["success"]
    assert "Zielendlage nicht bestätigt" in data["message"]
    assert guest.storage.data["passes"][0]["last_used_at"] is None
    assert (await guest.manager.async_list_activity())[0]["event_type"] == "partial"
    assert not any(kind == EVENT_PASS_USED for kind, _ in gate.events)


@pytest.mark.parametrize(
    "goal,target,opposite,outcome",
    [
        ("open", OPEN, CLOSED, "opened"),
        ("closed", CLOSED, OPEN, "closed"),
    ],
)
async def test_complete_directed_journey_consumes_only_one_use(
    guest, monkeypatch, goal, target, opposite, outcome
):
    monkeypatch.setattr(feedback, "SETTLE_SECONDS", 0.001)
    gate = FeedbackGate(guest, goal=goal)
    gate.change(target, "off")
    gate.change(opposite, "on")

    async def journey(*args, **kwargs):
        gate.change(MOTION, "on")
        gate.change(opposite, "off")
        gate.change(target, "on")
        gate.change(MOTION, "off")

    guest.hass.services.async_call.side_effect = journey
    _, url, _ = await create(guest, max_uses=2)
    operation_id = await start(guest, url)
    _, data = await finish(guest, url, operation_id)
    assert data["outcome"] == outcome and data["success"]
    assert data["remaining_uses"] == 1
    assert guest.storage.data["passes"][0]["use_count"] == 1
    assert gate.listeners == []


@pytest.mark.parametrize(
    "entity,value,outcome",
    [
        ("button.garage", "unavailable", "actuator_unavailable"),
        ("button.garage", None, "actuator_unavailable"),
        (MOTION, "unavailable", "feedback_unavailable"),
        (OPEN, "unknown", "feedback_unavailable"),
        (CLOSED, None, "feedback_unavailable"),
        (MOTION, "on", "already_moving"),
        (OPEN, "on", "feedback_inconsistent"),
    ],
)
async def test_failed_preflight_sends_no_command_and_preserves_use(
    guest, entity, value, outcome
):
    gate = FeedbackGate(guest)
    gate.change(entity, value)
    _, url, _ = await create(guest)
    operation_id = await start(guest, url)
    status, data = await finish(guest, url, operation_id)
    assert status in {409, 503}
    assert data["outcome"] == outcome
    assert not data["consumed"] and data["remaining_uses"] == 1
    guest.hass.services.async_call.assert_not_called()
    assert guest.storage.data["passes"][0]["use_count"] == 0
    assert gate.listeners == [] and not guest.server._busy_resources


@pytest.mark.parametrize(
    "goal,target,opposite", [("open", OPEN, CLOSED), ("closed", CLOSED, OPEN)]
)
async def test_existing_explicit_goal_is_noop(guest, goal, target, opposite):
    gate = FeedbackGate(guest, goal=goal)
    gate.change(target, "on")
    gate.change(opposite, "off")
    _, url, _ = await create(guest)
    operation_id = await start(guest, url)
    status, data = await finish(guest, url, operation_id)
    assert status == 200 and data["outcome"] == "already_" + goal
    assert not data["consumed"] and not data["confirmed"]
    assert data["completed"] and data["remaining_uses"] == 1
    guest.hass.services.async_call.assert_not_called()


async def test_feedback_lost_after_dispatch_is_latched_and_counted(guest):
    gate = FeedbackGate(guest)

    async def action(*args, **kwargs):
        gate.change(MOTION, "unavailable")
        gate.change(MOTION, "on")

    guest.hass.services.async_call.side_effect = action
    _, url, _ = await create(guest)
    operation_id = await start(guest, url)
    _, data = await finish(guest, url, operation_id)
    assert data["outcome"] == "feedback_unavailable"
    assert not data["confirmed"] and data["consumed"]
    assert gate.listeners == []


async def test_result_needs_original_credentials_and_is_private(guest):
    FeedbackGate(guest)
    _, url, _ = await create(guest)
    operation_id = await start(guest, url)
    _, data = await finish(guest, url, operation_id)
    for wrong in (
        url + "wrong/result/" + operation_id,
        url.replace("/one/", "/two/") + "/result/" + operation_id,
        url + "/result/not-the-operation",
    ):
        assert (await guest.client.get(wrong)).status == 404
    _, other_url, _ = await create(guest)
    assert (await guest.client.get(other_url + "/result/" + operation_id)).status == 404
    assert not any("entity" in key or "secret" in key for key in data)
    response = await guest.client.get(url + "/result/" + operation_id)
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("same_actor", [True, False])
async def test_two_ports_share_actuator_and_feedback_locks(guest, same_actor):
    gate = FeedbackGate(guest)
    started, release = asyncio.Event(), asyncio.Event()

    async def action(*args, **kwargs):
        started.set()
        await release.wait()
        gate.change(MOTION, "on")

    guest.hass.services.async_call.side_effect = action
    _, url, _ = await create(guest)
    operation_id = await start(guest, url)
    await asyncio.wait_for(started.wait(), 1)
    manager = PassManager(SnapshotStorage())
    record, secret = await manager.async_create(
        label="Second", duration_hours=1, max_uses=1
    )
    config = dict(guest.config)
    if not same_actor:
        config[CONF_ENTITY_ID] = "button.other"
        gate.states["button.other"] = SimpleNamespace(state="unknown")
    other = GuestServer(guest.hass, 1)
    other.register("two", manager, config)
    other_url = f"/gate-pass/api/two/{record['pass_id']}/{secret}"
    async with TestClient(TestServer(other.create_app())) as client:
        response = await client.post(other_url + "/open", json={})
        assert response.status == 409
        assert (await manager.async_get_valid(record["pass_id"], secret))[
            "use_count"
        ] == 0
    release.set()
    await finish(guest, url, operation_id)
    guest.hass.services.async_call.assert_awaited_once()
    assert not other._busy_resources


async def test_two_passes_for_same_entry_cannot_share_feedback(guest):
    FeedbackGate(guest)
    _, first_url, _ = await create(guest)
    _, second_url, _ = await create(guest)
    operation_id = await start(guest, first_url)
    assert (await guest.client.post(second_url + "/open", json={})).status == 409
    await finish(guest, first_url, operation_id)
    guest.hass.services.async_call.assert_awaited_once()


async def test_no_feedback_only_confirms_command_and_never_success_sensor(guest):
    _, url, _ = await create(guest)
    response = await guest.client.post(url + "/open", json={})
    data = await response.json()
    assert response.status == 200 and data["outcome"] == "command_sent"
    assert not data["success"] and not data["confirmed"]
    assert data["consumed"] and "nicht überprüft" in data["message"]
    assert (await guest.manager.async_list_activity())[0][
        "event_type"
    ] == "command_sent"
    assert guest.storage.data["passes"][0]["last_used_at"] is None
    assert guest.hass.bus.async_fire.call_args.args[0] == EVENT_PASS_ATTEMPTED


async def test_feedback_goal_cannot_be_overridden_by_public_request(guest):
    gate = FeedbackGate(guest, goal="open")
    guest.hass.services.async_call.side_effect = lambda *a, **k: gate.change(
        MOTION, "on"
    )
    _, url, _ = await create(guest)
    operation_id = await start(guest, url, {CONF_FEEDBACK_GOAL: "movement"})
    _, data = await finish(guest, url, operation_id)
    assert data["outcome"] == "target_unconfirmed"
    assert not data["success"]
