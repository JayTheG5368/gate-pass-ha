"""Exercise fresh motion, separate deadlines, end contacts, and cleanup."""

import asyncio
from datetime import datetime, timedelta, timezone
from itertools import permutations
from types import SimpleNamespace

import pytest

from custom_components.gate_pass import feedback
from custom_components.gate_pass.const import (
    CONF_CLOSED_ACTIVE_STATE,
    CONF_CLOSED_ENTITY_ID,
    CONF_FEEDBACK_GOAL,
    CONF_MOVEMENT_ACTIVE_STATE,
    CONF_MOVEMENT_ENTITY_ID,
    CONF_MOVEMENT_TIMEOUT,
    CONF_OPEN_ACTIVE_STATE,
    CONF_OPEN_ENTITY_ID,
    CONF_TRAVEL_TIMEOUT,
)
from custom_components.gate_pass.feedback import FeedbackError, FeedbackMonitor

MOTION = "binary_sensor.moving"
OPEN = "binary_sensor.open"
CLOSED = "binary_sensor.closed"


class Gate:
    """Deliver state events with real transition timestamps to registered listeners."""

    def __init__(self):
        now = datetime.now(timezone.utc)
        self.states = {
            entity_id: SimpleNamespace(state=value, last_changed=now)
            for entity_id, value in ((MOTION, "off"), (OPEN, "off"), (CLOSED, "on"))
        }
        self.listeners = []
        self.config = {
            CONF_MOVEMENT_ENTITY_ID: MOTION,
            CONF_OPEN_ENTITY_ID: OPEN,
            CONF_CLOSED_ENTITY_ID: CLOSED,
            CONF_MOVEMENT_TIMEOUT: 0.05,
            CONF_TRAVEL_TIMEOUT: 0.08,
        }

    def subscribe(self, hass, entity_ids, listener):
        assert hass is self
        record = (set(entity_ids), listener)
        self.listeners.append(record)
        return lambda: self.listeners.remove(record)

    def change(self, entity_id, value, *, at=None):
        old = self.states.get(entity_id)
        timestamp = at or datetime.now(timezone.utc)
        new = (
            None
            if value is None
            else SimpleNamespace(state=value, last_changed=timestamp)
        )
        self.states[entity_id] = new
        self.emit(entity_id, old, new, at=timestamp)

    def emit(self, entity_id, old, new, *, at=None):
        event = SimpleNamespace(
            data={"entity_id": entity_id, "old_state": old, "new_state": new},
            time_fired=at or datetime.now(timezone.utc),
        )
        for entity_ids, listener in tuple(self.listeners):
            if entity_id in entity_ids:
                listener(event)

    def monitor(self, goal="movement"):
        monitor = FeedbackMonitor(self, {**self.config, CONF_FEEDBACK_GOAL: goal})
        assert monitor.preflight() is None
        monitor.start()
        assert len(self.listeners) == 1
        return monitor


@pytest.fixture
def gate(monkeypatch):
    gate = Gate()
    monkeypatch.setattr(feedback, "async_track_state_change_event", gate.subscribe)
    monkeypatch.setattr(feedback, "SETTLE_SECONDS", 0.005)
    return gate


@pytest.mark.parametrize("entity_id", [MOTION, OPEN, CLOSED])
@pytest.mark.parametrize("value", [None, "unknown", "unavailable", "invalid"])
def test_preflight_requires_available_binary_feedback(gate, entity_id, value):
    gate.states[entity_id] = None if value is None else SimpleNamespace(state=value)
    with pytest.raises(FeedbackError, match="feedback_unavailable"):
        FeedbackMonitor(gate, gate.config).preflight()
    assert gate.listeners == []


def test_preflight_refuses_existing_motion_and_opposite_active_contacts(gate):
    gate.change(MOTION, "on")
    with pytest.raises(FeedbackError, match="already_moving"):
        FeedbackMonitor(gate, gate.config).preflight()
    gate.change(OPEN, "on")
    with pytest.raises(FeedbackError, match="already_moving"):
        FeedbackMonitor(gate, gate.config).preflight()
    gate.change(MOTION, "off")
    with pytest.raises(FeedbackError, match="feedback_inconsistent"):
        FeedbackMonitor(gate, gate.config).preflight()
    assert gate.listeners == []


async def test_async_preflight_allows_transient_overlap_to_settle(gate):
    gate.change(OPEN, "on")
    monitor = FeedbackMonitor(gate, {**gate.config, CONF_FEEDBACK_GOAL: "open"})
    checking = asyncio.create_task(monitor.async_preflight())
    await asyncio.sleep(0)
    assert not checking.done()
    gate.change(CLOSED, "off")
    result = await checking
    assert result.outcome == "already_open"
    assert not result.confirmed
    assert gate.listeners == []


@pytest.mark.parametrize("after", ["on", "unavailable"])
async def test_async_preflight_rechecks_all_feedback_after_overlap(gate, after):
    gate.change(OPEN, "on")
    monitor = FeedbackMonitor(gate, gate.config)
    checking = asyncio.create_task(monitor.async_preflight())
    await asyncio.sleep(0)
    gate.change(OPEN, after)
    expected = "feedback_inconsistent" if after == "on" else "feedback_unavailable"
    with pytest.raises(FeedbackError, match=expected):
        await checking
    assert gate.listeners == []


async def test_async_preflight_can_be_cancelled_before_any_listener_is_registered(gate):
    gate.change(OPEN, "on")
    monitor = FeedbackMonitor(gate, gate.config)
    checking = asyncio.create_task(monitor.async_preflight())
    await asyncio.sleep(0)
    checking.cancel()
    with pytest.raises(asyncio.CancelledError):
        await checking
    monitor.close()
    assert gate.listeners == []


@pytest.mark.parametrize(
    "goal,target,opposite", [("open", OPEN, CLOSED), ("closed", CLOSED, OPEN)]
)
def test_already_at_explicit_goal_requires_no_new_action(gate, goal, target, opposite):
    gate.change(target, "on")
    gate.change(opposite, "off")
    result = FeedbackMonitor(
        gate, {**gate.config, CONF_FEEDBACK_GOAL: goal}
    ).preflight()
    assert result.outcome == "already_" + goal
    assert result.completed
    assert not result.confirmed
    assert gate.listeners == []
    # A neutral impulse can have another intention: do not infer it from position.
    assert FeedbackMonitor(gate, gate.config).preflight() is None


def test_stationary_between_endpoints_is_not_a_sensor_error(gate):
    gate.change(CLOSED, "off")
    assert FeedbackMonitor(gate, gate.config).preflight() is None


async def test_motion_during_service_call_is_captured_before_wait(gate):
    monitor = gate.monitor()
    assert not monitor.confirmed
    gate.change(MOTION, "on")
    assert monitor.confirmed
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "motion_confirmed",
        True,
        True,
    )
    assert gate.listeners == []
    assert monitor.confirmed
    monitor.close()


async def test_independent_raw_active_state_polarities(gate):
    gate.config.update(
        {
            CONF_MOVEMENT_ACTIVE_STATE: "off",
            CONF_OPEN_ACTIVE_STATE: "off",
            CONF_CLOSED_ACTIVE_STATE: "on",
        }
    )
    gate.change(MOTION, "on")
    gate.change(OPEN, "on")
    monitor = gate.monitor("open")
    gate.change(MOTION, "off")
    gate.change(CLOSED, "off")
    gate.change(OPEN, "off")
    gate.change(MOTION, "on")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "opened",
        True,
        True,
    )
    assert gate.listeners == []


async def test_motion_only_configuration_is_supported(gate):
    gate.config.pop(CONF_OPEN_ENTITY_ID)
    gate.config.pop(CONF_CLOSED_ENTITY_ID)
    monitor = gate.monitor()
    assert monitor.entity_ids == (MOTION,)
    gate.change(MOTION, "on")
    assert (await monitor.async_wait()).outcome == "motion_confirmed"


async def test_attribute_updates_do_not_confirm_movement(gate):
    monitor = gate.monitor()
    gate.change(MOTION, "off")
    gate.change(CLOSED, "on")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "movement_unconfirmed",
        False,
        False,
    )
    assert gate.listeners == []


@pytest.mark.parametrize("stale_field", ["event", "state"])
async def test_events_from_before_dispatch_cannot_confirm_movement(gate, stale_field):
    monitor = gate.monitor()
    stale = datetime.now(timezone.utc) - timedelta(seconds=1)
    now = datetime.now(timezone.utc)
    gate.emit(
        MOTION,
        SimpleNamespace(state="off"),
        SimpleNamespace(
            state="on", last_changed=stale if stale_field == "state" else now
        ),
        at=stale if stale_field == "event" else now,
    )
    assert not monitor.confirmed
    gate.change(MOTION, "on")
    assert (await monitor.async_wait()).outcome == "motion_confirmed"


@pytest.mark.parametrize("entity_id", [MOTION, OPEN, CLOSED])
@pytest.mark.parametrize("bad_value", [None, "unknown", "unavailable"])
async def test_lost_feedback_latches_and_reconnect_cannot_confirm(
    gate, entity_id, bad_value
):
    monitor = gate.monitor("open")
    gate.change(entity_id, bad_value)
    gate.change(entity_id, "on")
    gate.change(MOTION, "on")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "feedback_unavailable",
        False,
        False,
    )
    assert gate.listeners == []


async def test_reconnection_without_a_seen_outage_is_not_a_fresh_motion_edge(gate):
    monitor = gate.monitor()
    gate.emit(MOTION, SimpleNamespace(state="unavailable"), SimpleNamespace(state="on"))
    result = await monitor.async_wait()
    assert result.outcome == "feedback_unavailable"
    assert not result.confirmed


async def test_unavailable_feedback_preserves_previously_confirmed_motion(gate):
    monitor = gate.monitor("open")
    gate.change(MOTION, "on")
    gate.change(OPEN, "unavailable")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "feedback_unavailable",
        True,
        False,
    )
    assert gate.listeners == []


ORDERINGS = [
    order
    for order in permutations(("motion_on", "motion_off", "target_on", "opposite_off"))
    if order.index("motion_on") < order.index("motion_off")
]


@pytest.mark.parametrize("order", ORDERINGS)
@pytest.mark.parametrize(
    "goal,target,opposite,outcome",
    [("open", OPEN, CLOSED, "opened"), ("closed", CLOSED, OPEN, "closed")],
)
async def test_directed_completion_handles_sensor_arrival_orders(
    gate, order, goal, target, opposite, outcome
):
    gate.change(target, "off")
    gate.change(opposite, "on")
    monitor = gate.monitor(goal)
    changes = {
        "motion_on": (MOTION, "on"),
        "motion_off": (MOTION, "off"),
        "target_on": (target, "on"),
        "opposite_off": (opposite, "off"),
    }
    for step in order:
        gate.change(*changes[step])
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (outcome, True, True)
    assert gate.listeners == []


async def test_final_position_must_stay_plausible_through_settle_interval(gate):
    monitor = gate.monitor("open")
    gate.change(MOTION, "on")
    gate.change(CLOSED, "off")
    gate.change(OPEN, "on")
    gate.change(MOTION, "off")
    gate.change(OPEN, "off")
    waiting = asyncio.create_task(monitor.async_wait())
    await asyncio.sleep(feedback.SETTLE_SECONDS * 2)
    assert not waiting.done()
    gate.change(OPEN, "on")
    assert (await waiting).outcome == "opened"


async def test_target_contact_without_new_motion_does_not_confirm_a_new_action(gate):
    monitor = gate.monitor("open")
    gate.change(CLOSED, "off")
    gate.change(OPEN, "on")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "movement_unconfirmed",
        False,
        False,
    )


@pytest.mark.parametrize("wrong_endpoint", [False, True])
async def test_motion_without_target_keeps_partial_confirmation(gate, wrong_endpoint):
    monitor = gate.monitor("open")
    gate.change(CLOSED, "off")
    gate.change(MOTION, "on")
    gate.change(MOTION, "off")
    if wrong_endpoint:
        gate.change(CLOSED, "on")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "target_unconfirmed",
        True,
        False,
    )
    assert gate.listeners == []


async def test_reaction_deadline_does_not_cut_short_confirmed_travel(gate):
    gate.config[CONF_MOVEMENT_TIMEOUT] = 0.01
    monitor = gate.monitor("open")
    gate.change(MOTION, "on")
    await asyncio.sleep(0.02)
    gate.change(CLOSED, "off")
    gate.change(OPEN, "on")
    gate.change(MOTION, "off")
    assert (await monitor.async_wait()).outcome == "opened"


async def test_travel_timeout_starts_at_motion_edge_not_dispatch(gate):
    gate.config[CONF_MOVEMENT_TIMEOUT] = 0.08
    gate.config[CONF_TRAVEL_TIMEOUT] = 0.025
    monitor = gate.monitor("open")
    await asyncio.sleep(0.03)
    gate.change(MOTION, "on")
    gate.change(CLOSED, "off")
    gate.change(OPEN, "on")
    gate.change(MOTION, "off")
    assert (await monitor.async_wait()).outcome == "opened"


async def test_persistent_contradictory_contacts_fail_with_partial_confirmation(gate):
    monitor = gate.monitor("open")
    gate.change(MOTION, "on")
    gate.change(OPEN, "on")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "feedback_inconsistent",
        True,
        False,
    )
    assert gate.listeners == []


async def test_motion_goal_does_not_complete_during_contradictory_contacts(gate):
    monitor = gate.monitor()
    gate.change(OPEN, "on")
    gate.change(MOTION, "on")
    result = await monitor.async_wait()
    assert (result.outcome, result.confirmed, result.completed) == (
        "feedback_inconsistent",
        True,
        False,
    )


async def test_motion_goal_can_confirm_after_transient_overlap_clears(gate):
    monitor = gate.monitor()
    gate.change(OPEN, "on")
    gate.change(MOTION, "on")
    gate.change(CLOSED, "off")
    assert (await monitor.async_wait()).outcome == "motion_confirmed"


async def test_cancelled_wait_removes_listener_and_every_timer(gate):
    monitor = gate.monitor("open")
    gate.change(MOTION, "on")
    gate.change(OPEN, "on")
    task = asyncio.create_task(monitor.async_wait())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert gate.listeners == []
    assert monitor.confirmed
    assert all(
        getattr(monitor, name) is None
        for name in (
            "_reaction_timer",
            "_travel_timer",
            "_overlap_timer",
            "_completion_timer",
        )
    )
    monitor.close()


async def test_failed_service_can_close_without_waiting(gate):
    monitor = gate.monitor()
    monitor.close()
    assert gate.listeners == []
    with pytest.raises(asyncio.CancelledError):
        await monitor.async_wait()


async def test_start_rechecks_feedback_after_preflight(gate):
    monitor = FeedbackMonitor(gate, gate.config)
    assert monitor.preflight() is None
    gate.change(MOTION, "on")
    with pytest.raises(FeedbackError, match="already_moving"):
        monitor.start()
    assert gate.listeners == []
