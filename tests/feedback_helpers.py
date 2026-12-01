"""Small state/event adapter used by real HTTP feedback tests."""

from datetime import datetime, timezone
from types import SimpleNamespace

from custom_components.gate_pass.const import (
    CONF_CLOSED_ENTITY_ID,
    CONF_FEEDBACK_GOAL,
    CONF_MOVEMENT_ENTITY_ID,
    CONF_MOVEMENT_TIMEOUT,
    CONF_OPEN_ENTITY_ID,
    CONF_TRAVEL_TIMEOUT,
)

MOTION = "binary_sensor.moving"
OPEN = "binary_sensor.open"
CLOSED = "binary_sensor.closed"


class FeedbackGate:
    """Change raw hardware states and emit the same data HA listeners consume."""

    def __init__(self, guest, *, goal="movement"):
        self.listeners = []
        self.events = []
        now = datetime.now(timezone.utc)
        self.states = {
            entity_id: SimpleNamespace(state=value, last_changed=now)
            for entity_id, value in (
                ("button.garage", "unknown"),
                (MOTION, "off"),
                (OPEN, "off"),
                (CLOSED, "on"),
            )
        }
        guest.config.update(
            {
                CONF_MOVEMENT_ENTITY_ID: MOTION,
                CONF_OPEN_ENTITY_ID: OPEN,
                CONF_CLOSED_ENTITY_ID: CLOSED,
                CONF_FEEDBACK_GOAL: goal,
                CONF_MOVEMENT_TIMEOUT: 0.03,
                CONF_TRAVEL_TIMEOUT: 0.04,
            }
        )
        guest.hass.states = self.states
        guest.hass.bus = self

    def async_listen(self, event_type, callback):
        record = (event_type, callback)
        self.listeners.append(record)
        return lambda: self.listeners.remove(record)

    def async_fire(self, event_type, data):
        self.events.append((event_type, data))
        event = SimpleNamespace(data=data, time_fired=datetime.now(timezone.utc))
        for kind, callback in tuple(self.listeners):
            if kind == event_type:
                callback(event)

    def change(self, entity_id, value):
        old = self.states.get(entity_id)
        new = (
            None
            if value is None
            else SimpleNamespace(state=value, last_changed=datetime.now(timezone.utc))
        )
        self.states[entity_id] = new
        self.async_fire(
            "state_changed",
            {
                "entity_id": entity_id,
                "old_state": old,
                "new_state": new,
            },
        )
