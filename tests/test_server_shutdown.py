"""Keep physical attempts accounted for during service failures and reloads."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.gate_pass import server as server_module
from custom_components.gate_pass.const import (
    CONF_CLOSED_ENTITY_ID,
    CONF_ENTITY_ID,
    CONF_GUEST_PORT,
    CONF_MOVEMENT_ENTITY_ID,
    CONF_MOVEMENT_TIMEOUT,
    CONF_OPEN_ENTITY_ID,
    DATA_RUNTIMES,
    DATA_SERVER_LOCKS,
    DATA_SERVERS,
    DOMAIN,
    EVENT_PASS_ATTEMPTED,
    EVENT_PASS_USED,
)
from custom_components.gate_pass.pass_manager import PassManager, PassUnavailableError

from .feedback_helpers import MOTION, FeedbackGate
from .test_integration_lifecycle import integration as integration  # noqa: PLC0414
from .test_server_http import SnapshotStorage, create
from .test_server_http import guest as guest  # noqa: PLC0414


@pytest.fixture(autouse=True)
async def cleanup_background_operations(guest):
    """Never leave local service tasks running after a failed assertion."""
    yield
    await guest.server.async_stop()


async def open_operation(guest, url):
    response = await guest.client.post(url + "/open", json={})
    assert response.status == 202
    operation_id = (await response.json())["operation_id"]
    return guest.server._operations[operation_id], url + "/result/" + operation_id


async def assert_exhausted_after_reload(guest, record, secret):
    reloaded = PassManager(guest.storage, action=("button.garage", "button.press"))
    await reloaded.async_load()
    with pytest.raises(PassUnavailableError):
        await reloaded.async_get_valid(record["pass_id"], secret)


@pytest.mark.parametrize("feedback_enabled", [False, True])
async def test_service_timeout_consumes_ambiguous_attempt(
    guest, monkeypatch, feedback_enabled
):
    monkeypatch.setattr(server_module, "SERVICE_CALL_TIMEOUT", 0.02)
    gate = FeedbackGate(guest) if feedback_enabled else None
    record, url, secret = await create(guest)

    async def stalled_service(*args, **kwargs):
        await asyncio.Event().wait()

    guest.hass.services.async_call.side_effect = stalled_service
    if feedback_enabled:
        operation, result_url = await open_operation(guest, url)
        await asyncio.wait_for(operation.task, 2)
        response = await guest.client.get(result_url)
    else:
        response = await guest.client.post(url + "/open", json={})
    data = await response.json()
    assert data["outcome"] == "service_timeout"
    assert data["consumed"] is True
    assert data["confirmed"] is False
    assert data["success"] is False
    assert data["remaining_uses"] == 0
    assert guest.storage.data["passes"][0]["use_count"] == 1
    assert guest.storage.data["passes"][0]["last_used_at"] is None
    assert guest.storage.data["activity"][-1]["event_type"] == "unconfirmed"
    assert not guest.server._busy_resources
    assert not guest.manager._reserved
    if gate is not None:
        assert not gate.listeners
    guest.hass.services.async_call.assert_awaited_once()
    await assert_exhausted_after_reload(guest, record, secret)


async def test_service_error_after_known_motion_consumes_partial_result(guest):
    gate = FeedbackGate(guest, goal="open")
    record, url, secret = await create(guest)

    async def moved_then_failed(*args, **kwargs):
        gate.change(MOTION, "on")
        raise RuntimeError("error after the gate has physically moved")

    guest.hass.services.async_call.side_effect = moved_then_failed
    operation, result_url = await open_operation(guest, url)
    await asyncio.wait_for(operation.task, 2)
    result = await (await guest.client.get(result_url)).json()
    assert result["outcome"] == "action_failed"
    assert result["consumed"] is True
    assert result["confirmed"] is True
    assert result["completed"] is False
    assert result["success"] is False
    assert result["remaining_uses"] == 0
    assert "Torbewegung bestätigt" in result["message"]
    assert guest.storage.data["activity"][-1]["event_type"] == "partial"
    assert guest.storage.data["passes"][0]["last_used_at"] is None
    assert not any(event == EVENT_PASS_USED for event, _ in gate.events)
    attempts = [data for event, data in gate.events if event == EVENT_PASS_ATTEMPTED]
    assert len(attempts) == 1
    assert attempts[0]["confirmed"] is True
    assert not gate.listeners
    assert not guest.server._busy_resources
    await assert_exhausted_after_reload(guest, record, secret)


@pytest.mark.parametrize("stage", ["service", "feedback"])
async def test_server_stop_cancels_inflight_attempt_and_persists_use(guest, stage):
    gate = FeedbackGate(guest)
    guest.config[CONF_MOVEMENT_TIMEOUT] = 1
    record, url, secret = await create(guest)
    started = asyncio.Event()

    async def action(*args, **kwargs):
        started.set()
        if stage == "service":
            await asyncio.Event().wait()

    guest.hass.services.async_call.side_effect = action
    operation, _ = await open_operation(guest, url)
    await asyncio.wait_for(started.wait(), 2)
    assert not operation.task.done()
    await asyncio.wait_for(guest.server.async_stop(), 2)
    assert operation.task.cancelled()
    assert not gate.listeners
    assert not guest.server._busy_resources
    assert not guest.manager._reserved
    assert guest.storage.data["passes"][0]["use_count"] == 1
    assert guest.storage.data["passes"][0]["last_outcome"] == "cancelled"
    assert guest.storage.data["passes"][0]["last_used_at"] is None
    assert (await guest.client.post(url + "/open", json={})).status == 503
    guest.hass.services.async_call.assert_awaited_once()
    await assert_exhausted_after_reload(guest, record, secret)


async def test_cancel_before_worker_starts_releases_without_using_pass(guest):
    gate = FeedbackGate(guest)
    record, url, secret = await create(guest)
    request = SimpleNamespace(
        match_info={
            "entry_id": "one",
            "pass_id": record["pass_id"],
            "secret": secret,
        },
        headers={"Content-Type": "application/json"},
        json=AsyncMock(return_value={}),
    )
    # Invoke directly so cancellation occurs before the scheduled task can take
    # its first step; no worker try/finally exists on this cancellation path.
    response = await guest.server._handle_open(request)
    operation_id = json.loads(response.text)["operation_id"]
    operation = guest.server._operations[operation_id]
    assert not operation.started
    await asyncio.wait_for(guest.server.async_cancel_operations("one"), 2)
    assert operation.task.cancelled()
    assert not gate.listeners
    assert not guest.server._busy_resources
    assert not guest.manager._reserved
    assert (await guest.manager.async_get_valid(record["pass_id"], secret))[
        "use_count"
    ] == 0
    assert guest.storage.data["passes"][0]["use_count"] == 0
    guest.hass.services.async_call.assert_not_called()
    result_response = await guest.client.get(url + "/result/" + operation_id)
    result = await result_response.json()
    assert result_response.status == 503
    assert result["outcome"] == "not_dispatched"
    assert result["consumed"] is False
    assert result["remaining_uses"] == 1
    assert not result.get("pending")


async def test_entry_reload_rejects_request_already_waiting_in_reservation(
    guest, monkeypatch
):
    FeedbackGate(guest)
    guest.config[CONF_MOVEMENT_TIMEOUT] = 1
    _, first_url, _ = await create(guest)
    next_record, next_url, next_secret = await create(guest)
    started, reserved, resume = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def stalled_service(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    guest.hass.services.async_call.side_effect = stalled_service
    first_operation, _ = await open_operation(guest, first_url)
    await asyncio.wait_for(started.wait(), 2)
    original_reserve = guest.manager.async_reserve_use

    async def delayed_reservation(pass_id, secret):
        record = await original_reserve(pass_id, secret)
        if pass_id == next_record["pass_id"]:
            reserved.set()
            await resume.wait()
        return record

    monkeypatch.setattr(guest.manager, "async_reserve_use", delayed_reservation)
    request = SimpleNamespace(
        match_info={
            "entry_id": "one",
            "pass_id": next_record["pass_id"],
            "secret": next_secret,
        },
        headers={"Content-Type": "application/json"},
        json=AsyncMock(return_value={}),
    )
    incoming = asyncio.create_task(guest.server._handle_open(request))
    try:
        await asyncio.wait_for(reserved.wait(), 2)
        await asyncio.wait_for(guest.server.async_cancel_operations("one"), 2)
        assert first_operation.task.cancelled()
        # The old command no longer holds the hardware lock. This pending
        # request must still be rejected after its reservation await resumes.
        assert not guest.server._busy_resources
        resume.set()
        response = await asyncio.wait_for(incoming, 2)
        assert response.status == 503
        assert not guest.manager._reserved
        assert (
            await guest.manager.async_get_valid(next_record["pass_id"], next_secret)
        )["use_count"] == 0
        # Requests first arriving during the same reload window are also denied.
        assert (await guest.client.post(next_url + "/open", json={})).status == 503
        guest.hass.services.async_call.assert_awaited_once()
    finally:
        resume.set()
        if not incoming.done():
            incoming.cancel()
        await asyncio.gather(incoming, return_exceptions=True)


async def test_entry_unload_leaves_other_gate_operation_running(guest, integration):
    gate = FeedbackGate(guest)
    guest.config.update({CONF_MOVEMENT_TIMEOUT: 1, CONF_GUEST_PORT: 0})
    other_storage = SnapshotStorage()
    other_manager = PassManager(other_storage, action=("button.other", "button.press"))
    await other_manager.async_load()
    other_config = {
        **guest.config,
        CONF_ENTITY_ID: "button.other",
        CONF_MOVEMENT_ENTITY_ID: "binary_sensor.other_moving",
        CONF_OPEN_ENTITY_ID: "binary_sensor.other_open",
        CONF_CLOSED_ENTITY_ID: "binary_sensor.other_closed",
    }
    for entity_id, state in (
        ("button.other", "unknown"),
        ("binary_sensor.other_moving", "off"),
        ("binary_sensor.other_open", "off"),
        ("binary_sensor.other_closed", "on"),
    ):
        gate.change(entity_id, state)
    guest.server.register("two", other_manager, other_config)
    domain = guest.hass.data[DOMAIN]
    domain[DATA_RUNTIMES] = {
        "one": integration.GatePassRuntime(
            "one", guest.config, guest.manager, guest.server
        ),
        "two": integration.GatePassRuntime(
            "two", other_config, other_manager, guest.server
        ),
    }
    domain[DATA_SERVERS] = {0: guest.server}
    domain[DATA_SERVER_LOCKS] = {}
    guest.hass.config_entries = SimpleNamespace(
        async_unload_platforms=AsyncMock(return_value=True),
    )
    first_started, second_started, finish_second = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )

    async def action(domain, service, data, **kwargs):
        if data["entity_id"] == "button.garage":
            first_started.set()
            await asyncio.Event().wait()
        second_started.set()
        await finish_second.wait()
        gate.change("binary_sensor.other_moving", "on")

    guest.hass.services.async_call.side_effect = action
    first_record, first_url, first_secret = await create(guest)
    second_record, second_secret = await other_manager.async_create(
        label="Other", duration_hours=1, max_uses=1
    )
    second_url = f"/gate-pass/api/two/{second_record['pass_id']}/{second_secret}"
    first_operation, _ = await open_operation(guest, first_url)
    second_operation, _ = await open_operation(guest, second_url)
    await asyncio.wait_for(
        asyncio.gather(first_started.wait(), second_started.wait()), 2
    )
    assert await asyncio.wait_for(
        integration.async_unload_entry(guest.hass, SimpleNamespace(entry_id="one")), 2
    )
    assert first_operation.task.cancelled()
    assert not second_operation.task.done()
    assert "button.garage" not in guest.server._busy_resources
    assert "button.other" in guest.server._busy_resources
    assert "one" not in guest.server._access_points
    assert "two" in guest.server._access_points
    assert not guest.server._stopping
    await assert_exhausted_after_reload(guest, first_record, first_secret)

    finish_second.set()
    await asyncio.wait_for(second_operation.task, 2)
    assert second_operation.result["outcome"] == "motion_confirmed"
    assert other_storage.data["passes"][0]["use_count"] == 1
    assert not gate.listeners
    assert not guest.server._busy_resources
    assert guest.hass.services.async_call.await_count == 2
