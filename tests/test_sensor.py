"""Exercise sensor outcome handling with narrow Home Assistant API doubles."""

import asyncio
import importlib.util
import sys
from datetime import datetime, timezone
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.gate_pass.const import (
    CONF_ACCESS_NAME,
    EVENT_PASS_ATTEMPTED,
    EVENT_PASS_USED,
)


@pytest.fixture
def sensor_module(monkeypatch):
    def module(name, **attributes):
        value = ModuleType(name)
        value.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, value)

    class SensorEntity:
        async def async_added_to_hass(self):
            self.unsubscribers = []
            self.writes = 0

        def async_on_remove(self, unsubscribe):
            self.unsubscribers.append(unsubscribe)

        def async_write_ha_state(self):
            self.writes += 1

    module("homeassistant.components")
    module(
        "homeassistant.components.sensor",
        SensorEntity=SensorEntity,
        SensorDeviceClass=SimpleNamespace(TIMESTAMP="timestamp"),
    )
    module("homeassistant.config_entries", ConfigEntry=object)
    module("homeassistant.helpers.device_registry", DeviceInfo=dict)
    module(
        "homeassistant.helpers.entity_platform", AddConfigEntryEntitiesCallback=object
    )
    monkeypatch.setattr(
        sys.modules["homeassistant.core"], "Event", object, raising=False
    )
    package = sys.modules["custom_components.gate_pass"]
    monkeypatch.setattr(package, "GatePassRuntime", object, raising=False)
    monkeypatch.setattr(
        package, "get_runtime", lambda hass, entry_id: hass.runtime, raising=False
    )
    name = "custom_components.gate_pass._sensor_test"
    path = Path(__file__).parents[1] / "custom_components/gate_pass/sensor.py"
    spec = importlib.util.spec_from_loader(name, SourceFileLoader(name, str(path)))
    loaded = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, loaded)
    spec.loader.exec_module(loaded)
    return loaded


def runtime(activity=None):
    return SimpleNamespace(
        entry_id="one",
        config={CONF_ACCESS_NAME: "Garage"},
        manager=SimpleNamespace(
            async_list_active=AsyncMock(return_value=[]),
            async_list_activity=AsyncMock(return_value=activity or []),
        ),
    )


def activity(**changes):
    return {
        "event_type": "used",
        "occurred_at": "2026-12-01T10:00:00+00:00",
        "label": "Guest",
        "use_count": 1,
        **changes,
    }


async def test_restores_only_completed_confirmed_usage(sensor_module):
    confirmed = activity(confirmed=True, completed=True)
    source = runtime(
        [
            activity(),
            activity(event_type="partial", confirmed=True, completed=False),
            activity(event_type="unconfirmed", confirmed=False, completed=False),
            confirmed,
        ]
    )
    entities = []

    await sensor_module.async_setup_entry(
        SimpleNamespace(runtime=source),
        SimpleNamespace(entry_id="one"),
        entities.extend,
    )

    last_used = entities[1]
    assert last_used._attr_native_value == datetime.fromisoformat(
        confirmed["occurred_at"]
    )
    assert last_used.extra_state_attributes == {"use_count": 1}


async def test_legacy_and_command_only_history_does_not_restore_success(sensor_module):
    source = runtime(
        [
            activity(),
            activity(event_type="command_sent", confirmed=False, completed=False),
        ]
    )
    entities = []

    await sensor_module.async_setup_entry(
        SimpleNamespace(runtime=source),
        SimpleNamespace(entry_id="one"),
        entities.extend,
    )

    assert entities[1]._attr_native_value is None
    assert entities[1].extra_state_attributes == {"use_count": None}


async def test_last_used_ignores_legacy_and_incomplete_live_events(sensor_module):
    sensor = sensor_module.GatePassLastUsedSensor(runtime(), None)
    sensor.writes = 0
    now = datetime.now(timezone.utc)
    for data in (
        {"config_entry_id": "one"},
        {"config_entry_id": "one", "confirmed": False, "completed": False},
        {"config_entry_id": "one", "confirmed": True, "completed": False},
        {"config_entry_id": "other", "confirmed": True, "completed": True},
    ):
        sensor._handle_used(SimpleNamespace(data=data, time_fired=now))
    assert sensor._attr_native_value is None
    assert sensor.writes == 0

    sensor._handle_used(
        SimpleNamespace(
            data={
                "config_entry_id": "one",
                "confirmed": True,
                "completed": True,
                "use_count": 2,
            },
            time_fired=now,
        )
    )
    assert sensor._attr_native_value == now
    assert sensor.extra_state_attributes == {"use_count": 2}
    assert sensor.writes == 1


async def test_attempt_event_refreshes_active_pass_count(sensor_module):
    source = runtime()
    source.manager.async_list_active.return_value = [{"pass_id": "remaining"}]
    sensor = sensor_module.GatePassActivePassesSensor(source, 2)
    listeners = {}
    tasks = []

    def listen(event_type, listener):
        listeners[event_type] = listener
        return lambda: listeners.pop(event_type, None)

    def create_task(coroutine):
        task = asyncio.create_task(coroutine)
        tasks.append(task)
        return task

    sensor.hass = SimpleNamespace(
        bus=SimpleNamespace(async_listen=listen), async_create_task=create_task
    )
    await sensor.async_added_to_hass()
    assert EVENT_PASS_USED in listeners
    assert EVENT_PASS_ATTEMPTED in listeners

    listeners[EVENT_PASS_ATTEMPTED](SimpleNamespace(data={"config_entry_id": "other"}))
    assert not tasks
    listeners[EVENT_PASS_ATTEMPTED](SimpleNamespace(data={"config_entry_id": "one"}))
    await asyncio.gather(*tasks)
    assert sensor._attr_native_value == 1
    assert sensor.writes == 1

    for unsubscribe in sensor.unsubscribers:
        unsubscribe()
    assert not listeners
