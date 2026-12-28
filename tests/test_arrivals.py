"""Simulate Companion registrations and GPS without physical equipment."""

import asyncio
import time
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant import helpers

from custom_components.gate_pass import arrivals

from .test_server_http import SnapshotStorage

ZONE = NS(state="0", attributes={"latitude": 50, "longitude": 7, "radius": 100})
RULE = {
    "phone": "mine",
    "enabled": True,
    "android_auto": False,
    "notify": False,
    "start": "00:00",
    "end": "00:00",
    "cooldown": 10,
}


def gps(lat, accuracy=10, age=0):
    return NS(
        state="home",
        attributes={
            "latitude": lat,
            "longitude": 7,
            "gps_accuracy": accuracy,
            "source_type": "gps",
        },
        last_updated=datetime.fromtimestamp(time.time() - age, timezone.utc),
    )


@pytest.mark.parametrize(
    "lat,accuracy,age,expected",
    [
        (50, 10, 0, "inside"),
        (50.002, 10, 0, "outside"),
        (50.0009, 10, 0, "edge"),
        (50, 90, 0, None),
        (50, 0, 0, None),
        (50, 5, 121, None),
        (100, 5, 0, None),
    ],
)
def test_gps(lat, accuracy, age, expected):
    assert arrivals.position(gps(lat, accuracy, age), ZONE, time.time()) == expected


def test_hours():
    assert arrivals.in_window("22:00", "05:00", "00:00")
    assert not arrivals.in_window("22:00", "05:00", "05:00")
    assert arrivals.in_window("12:00", "12:00", "01:00")
    assert not arrivals.in_window("12:00", "15:00", "05:00")


def test_registry_ownership(monkeypatch):
    entries = [
        NS(entry_id=uid, title="Phone", data={"user_id": uid}, disabled_by=None)
        for uid in ("mine", "other")
    ]

    def entities(registry, entry):
        return [
            NS(
                platform="mobile_app",
                domain=domain,
                entity_id=domain + "." + entry,
                device_id=device,
                disabled_by=None,
                unique_id="webhook_android_auto",
            )
            for domain, device in [
                ("device_tracker", entry),
                ("binary_sensor", entry),
                ("notify", "unrelated"),
            ]
        ]

    monkeypatch.setattr(
        helpers,
        "entity_registry",
        NS(async_get=lambda hass: None, async_entries_for_config_entry=entities),
        raising=False,
    )
    assert arrivals.phones(
        NS(config_entries=NS(async_entries=lambda _: entries)), "mine"
    ) == {
        "mine": {
            "name": "Phone",
            "tracker": "device_tracker.mine",
            "auto": "binary_sensor.mine",
            "notify": None,
        }
    }


@pytest.fixture
async def gate(monkeypatch):
    storage = SnapshotStorage()
    monkeypatch.setattr(arrivals, "Store", lambda *a: storage)
    devices = {
        "mine": {
            "name": "My phone",
            "tracker": "device_tracker.mine",
            "auto": "binary_sensor.auto",
            "notify": "notify.mine",
        }
    }
    monkeypatch.setattr(arrivals, "phones", lambda h, u: devices)
    callbacks = {}

    def track(h, ids, fn):
        callbacks[ids[0]] = fn
        return lambda: callbacks.pop(ids[0])

    monkeypatch.setattr(arrivals, "async_track_state_change_event", track)
    states = {"zone.gate": ZONE}
    tasks = []
    hass = NS(
        auth=NS(async_get_user=AsyncMock(return_value=NS(is_active=True))),
        config=NS(time_zone="Europe/Berlin"),
        states=NS(get=states.get, is_state=lambda k, v: states.get(k) == v),
        async_create_task=lambda coro: tasks.append(asyncio.create_task(coro)),
        bus=NS(async_fire=Mock()),
        services=NS(async_call=AsyncMock()),
    )
    runtime = NS(
        entry_id="gate",
        config={
            "access_name": "Gate",
            "entity_id": "cover.gate",
            "service": "cover.open_cover",
            "resident_user_ids": ["me"],
            "arrival_zone": "zone.gate",
        },
        server=NS(async_arrival=AsyncMock(return_value="command_sent")),
    )
    manager = arrivals.Arrivals(hass, runtime)
    await manager.load()

    async def report(*points, tracker="device_tracker.mine"):
        for point in points:
            states[tracker] = point
            callbacks[tracker](NS(data={"new_state": point}))
            await asyncio.gather(*tasks)

    return NS(
        m=manager,
        report=report,
        states=states,
        open=runtime.server.async_arrival,
        devices=devices,
        callbacks=callbacks,
    )


async def test_edge_cooldown_reload_and_revocation(gate):
    m = gate.m
    await m.save("me", RULE)
    await gate.report(gps(50), gps(50.002), None, gps(50))
    gate.open.assert_not_awaited()
    await gate.report(gps(50.002), gps(50.0009), gps(50), gps(50), gps(50.002), gps(50))
    gate.open.assert_awaited_once()
    await m.close()
    assert not gate.callbacks
    restored = arrivals.Arrivals(m.hass, m.runtime)
    await restored.load()
    await gate.report(gps(50.002), gps(50))
    gate.open.assert_awaited_once()
    await restored.close()
    m.config["resident_user_ids"] = []
    revoked = arrivals.Arrivals(m.hass, m.runtime)
    await revoked.load()
    assert not revoked.rules and not gate.callbacks


async def test_replacement_and_android_auto(gate):
    m = gate.m
    with pytest.raises(PermissionError):
        await m.save("other", RULE)
    with pytest.raises(ValueError):
        await m.save("me", dict(RULE, phone="other"))
    await m.save("me", RULE)
    gate.devices["new"] = dict(gate.devices["mine"], tracker="device_tracker.new")
    await m.save("me", dict(RULE, phone="new", android_auto=True, notify=True))
    assert list(gate.callbacks) == ["device_tracker.new"]
    await gate.report(gps(50.002), gps(50), tracker="device_tracker.new")
    gate.open.assert_not_awaited()
    gate.states["binary_sensor.auto"] = "on"
    await gate.report(gps(50.002), gps(50), tracker="device_tracker.new")
    gate.open.assert_awaited_once()
    m.hass.services.async_call.assert_awaited_once()


@pytest.mark.parametrize("loss", ["user", "ownership", "permission", "disabled"])
async def test_recheck_at_arrival(gate, loss):
    await gate.m.save("me", RULE)
    if loss == "user":
        gate.m.hass.auth.async_get_user.return_value.is_active = False
    elif loss == "ownership":
        gate.devices.clear()
    elif loss == "permission":
        gate.m.config["resident_user_ids"] = []
    else:
        await gate.m.save("me", dict(RULE, enabled=False))
        assert not gate.callbacks
        return
    await gate.report(gps(50.002), gps(50))
    gate.open.assert_not_awaited()


def add_cover(gate):
    gate.m.config["arrival_guards"] = {
        "cover.side": {
            "name": "Side",
            "closed_sensor": "binary_sensor.limit",
            "blockers": ["binary_sensor.beam"],
        }
    }
    gate.m.hass.data = {}
    for entity, state in [
        ("cover.side", "closed"),
        ("binary_sensor.limit", "on"),
        ("binary_sensor.beam", "off"),
    ]:
        gate.states[entity] = NS(
            state=state,
            attributes={},
            last_changed=datetime.fromtimestamp(time.time() - 15, timezone.utc),
        )


@pytest.mark.parametrize(
    "selection", [["primary"], ["cover.side"], ["primary", "cover.side"]]
)
async def test_selected_targets(gate, selection):
    add_cover(gate)
    await gate.m.save("me", dict(RULE, targets=selection))
    assert gate.m.view("me")["targets"] == {"primary": "Gate", "cover.side": "Side"}
    await gate.report(gps(50.002), gps(50))
    assert gate.open.await_count == int("primary" in selection)
    assert gate.m.hass.services.async_call.await_count == int("cover.side" in selection)
    if "cover.side" in selection:
        gate.m.hass.services.async_call.assert_awaited_once_with(
            "cover", "open_cover", {"entity_id": "cover.side"}, blocking=True
        )
    event = gate.m.hass.bus.async_fire.call_args.args[1]
    assert set(event["results"]) == set(selection)


async def test_parallel_attempts(gate):
    add_cover(gate)
    started = asyncio.Event()

    async def primary(entry_id):
        await asyncio.wait_for(started.wait(), 1)
        return "opened"

    async def cover(*args, **kwargs):
        started.set()

    gate.open.side_effect = primary
    gate.m.hass.services.async_call.side_effect = cover
    await gate.m.save("me", dict(RULE, targets=["primary", "cover.side"]))
    await gate.report(gps(50.002), gps(50))
    assert gate.m.hass.bus.async_fire.call_args.args[1]["results"] == {
        "primary": "opened",
        "cover.side": "command_sent",
    }


@pytest.mark.parametrize(
    "selection",
    [[], ["cover.unlisted"], ["primary", "primary"], ["cover.side", "cover.side"]],
)
async def test_disallowed_targets(gate, selection):
    add_cover(gate)
    with pytest.raises(ValueError):
        await gate.m.save("me", dict(RULE, targets=selection))
    assert not gate.m.rules


@pytest.mark.parametrize(
    "entity", ["cover.side", "binary_sensor.limit", "binary_sensor.beam"]
)
@pytest.mark.parametrize(
    "fault", ["unknown", "unavailable", "wrong", "unstable", "restored", "missing"]
)
async def test_independent_cover_checks(gate, entity, fault):
    add_cover(gate)
    state = gate.states[entity]
    if fault == "missing":
        del gate.states[entity]
    elif fault == "unstable":
        state.last_changed = datetime.now(timezone.utc)
    elif fault == "restored":
        state.attributes["restored"] = True
    else:
        state.state = (
            fault
            if fault != "wrong"
            else {"closed": "open", "off": "on", "on": "off"}[state.state]
        )
    await gate.m.save("me", dict(RULE, targets=["primary", "cover.side"]))
    await gate.report(gps(50.002), gps(50))
    gate.open.assert_awaited_once()
    gate.m.hass.services.async_call.assert_not_called()


async def test_target_removal_and_old_client(gate):
    add_cover(gate)
    await gate.m.save("me", dict(RULE, targets=["cover.side"]))
    with pytest.raises(ValueError):
        await gate.m.save("me", RULE)
    gate.m.config["arrival_guards"] = {}
    await gate.report(gps(50.002), gps(50))
    gate.open.assert_not_called()
    gate.m.hass.services.async_call.assert_not_called()


async def test_ambiguous_dispatch_not_retried(gate):
    from custom_components.gate_pass.arrival_targets import dispatch

    add_cover(gate)
    gate.m.hass.services.async_call.side_effect = TimeoutError()
    for expected in ["unconfirmed", "busy"]:
        assert (await dispatch(gate.m.hass, gate.m.runtime, ["cover.side"]))[
            "cover.side"
        ] == expected
    gate.m.hass.services.async_call.assert_awaited_once()


async def test_primary_blocked(gate):
    gate.m.config["arrival_blockers"] = ["binary_sensor.fault"]
    await gate.m.save("me", RULE)
    await gate.report(gps(50.002), gps(50))
    gate.open.assert_not_called()
