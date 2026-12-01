"""Verify a dispatched action using fresh, hardware-backed gate feedback."""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_CLOSED_ACTIVE_STATE,
    CONF_CLOSED_ENTITY_ID,
    CONF_FEEDBACK_GOAL,
    CONF_MOVEMENT_ACTIVE_STATE,
    CONF_MOVEMENT_ENTITY_ID,
    CONF_MOVEMENT_TIMEOUT,
    CONF_OPEN_ACTIVE_STATE,
    CONF_OPEN_ENTITY_ID,
    CONF_TRAVEL_TIMEOUT,
    DEFAULT_CLOSED_ACTIVE_STATE,
    DEFAULT_FEEDBACK_GOAL,
    DEFAULT_MOVEMENT_ACTIVE_STATE,
    DEFAULT_MOVEMENT_TIMEOUT,
    DEFAULT_OPEN_ACTIVE_STATE,
    DEFAULT_TRAVEL_TIMEOUT,
)

# Contacts can arrive in either order. Require a briefly stable final position,
# and allow the same interval for a transient overlap of opposite end contacts.
SETTLE_SECONDS = 0.2


@dataclass(frozen=True, slots=True)
class FeedbackResult:
    """Distinguish a physical response from completion of the requested goal."""

    outcome: str
    confirmed: bool
    completed: bool


class FeedbackError(Exception):
    """A pre-dispatch failure represented by a public-safe error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class FeedbackMonitor:
    """Observe one command without retrying it or retaining listeners afterward.

    Await ``async_preflight`` before dispatch, while shared hardware is locked.
    An ``already_*`` result means no command is necessary. Otherwise call
    ``start`` immediately before the service call, then await ``async_wait``
    after it. Always close in the caller's ``finally`` block too, so a failed
    service call cannot leave a listener behind.

    A fresh motion edge is required even for a directed goal. End contacts alone
    cannot substitute for the configured motion feedback. A directional goal
    additionally needs a fresh target edge and a plausible, settled end position.
    """

    def __init__(self, hass: HomeAssistant, config: Mapping[str, Any]) -> None:
        self.hass = hass
        self.goal = config.get(CONF_FEEDBACK_GOAL, DEFAULT_FEEDBACK_GOAL)
        self._movement = config.get(CONF_MOVEMENT_ENTITY_ID, "")
        self._open = config.get(CONF_OPEN_ENTITY_ID, "")
        self._closed = config.get(CONF_CLOSED_ENTITY_ID, "")
        self._active_states: dict[str, str] = {}
        for entity_id, active in (
            (
                self._movement,
                config.get(CONF_MOVEMENT_ACTIVE_STATE, DEFAULT_MOVEMENT_ACTIVE_STATE),
            ),
            (self._open, config.get(CONF_OPEN_ACTIVE_STATE, DEFAULT_OPEN_ACTIVE_STATE)),
            (
                self._closed,
                config.get(CONF_CLOSED_ACTIVE_STATE, DEFAULT_CLOSED_ACTIVE_STATE),
            ),
        ):
            if not isinstance(entity_id, str) or active not in ("on", "off"):
                raise FeedbackError("feedback_unavailable")
            if entity_id:
                if entity_id in self._active_states:
                    raise FeedbackError("feedback_inconsistent")
                self._active_states[entity_id] = active
        if (
            not self._movement
            or self.goal not in ("movement", "open", "closed")
            or bool(self._open) != bool(self._closed)
            or (self.goal != "movement" and not self._open)
        ):
            raise FeedbackError("feedback_unavailable")
        self._reaction_timeout = self._timeout(
            config.get(CONF_MOVEMENT_TIMEOUT, DEFAULT_MOVEMENT_TIMEOUT)
        )
        self._travel_timeout = self._timeout(
            config.get(CONF_TRAVEL_TIMEOUT, DEFAULT_TRAVEL_TIMEOUT)
        )
        self._states: dict[str, str] = {}
        self._started_at: datetime | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._reaction_deadline = 0.0
        self._travel_deadline = 0.0
        self._motion_seen = False
        self._target_seen = False
        self._future: asyncio.Future[FeedbackResult] | None = None
        self._unsubscribe: Callable[[], None] | None = None
        self._reaction_timer: asyncio.TimerHandle | None = None
        self._travel_timer: asyncio.TimerHandle | None = None
        self._overlap_timer: asyncio.TimerHandle | None = None
        self._completion_timer: asyncio.TimerHandle | None = None
        self._closed_monitor = False

    @staticmethod
    def _timeout(value: Any) -> float:
        try:
            seconds = float(value)
        except (TypeError, ValueError, OverflowError) as err:
            raise FeedbackError("feedback_unavailable") from err
        if isinstance(value, bool) or not math.isfinite(seconds) or seconds <= 0:
            raise FeedbackError("feedback_unavailable")
        return seconds

    @property
    def entity_ids(self) -> tuple[str, ...]:
        """Return the feedback resources that must be locked for this command."""
        return tuple(self._active_states)

    @property
    def confirmed(self) -> bool:
        """Whether a fresh motion edge has been observed for this command."""
        return self._motion_seen

    def _is_active(self, entity_id: str) -> bool:
        return (
            bool(entity_id)
            and self._states[entity_id] == self._active_states[entity_id]
        )

    def preflight(self) -> FeedbackResult | None:
        """Reject unavailable/inconsistent feedback before any command is sent."""
        for entity_id in self.entity_ids:
            state = self.hass.states.get(entity_id)
            value = getattr(state, "state", None)
            if value not in ("on", "off"):
                raise FeedbackError("feedback_unavailable")
            self._states[entity_id] = value
        if self._is_active(self._movement):
            raise FeedbackError("already_moving")
        if self._is_active(self._open) and self._is_active(self._closed):
            raise FeedbackError("feedback_inconsistent")
        if self.goal == "open" and self._is_active(self._open):
            return FeedbackResult("already_open", confirmed=False, completed=True)
        if self.goal == "closed" and self._is_active(self._closed):
            return FeedbackResult("already_closed", confirmed=False, completed=True)
        return None

    async def async_preflight(self) -> FeedbackResult | None:
        """Allow one short contact overlap to settle before rejecting dispatch.

        Read every sensor again after the grace interval: a target reached while
        waiting needs no command, and unavailable or moving feedback still blocks
        dispatch. No listener is installed until ``start`` captures its baseline.
        """
        try:
            return self.preflight()
        except FeedbackError as err:
            if err.code != "feedback_inconsistent":
                raise
        await asyncio.sleep(SETTLE_SECONDS)
        return self.preflight()

    def start(self) -> None:
        """Arm before dispatch, so feedback during the service call is captured."""
        if self._future is not None or self._closed_monitor:
            raise RuntimeError("Feedback monitor can only be started once")
        if already := self.preflight():
            raise FeedbackError(already.outcome)
        self._loop = asyncio.get_running_loop()
        self._future = self._loop.create_future()
        self._started_at = datetime.now(timezone.utc)
        self._reaction_deadline = self._loop.time() + self._reaction_timeout
        try:
            self._unsubscribe = async_track_state_change_event(
                self.hass, self.entity_ids, self._state_changed
            )
            self._reaction_timer = self._loop.call_at(
                self._reaction_deadline, self._reaction_expired
            )
        except BaseException:
            self.close()
            raise

    def _predates_command(self, event: Any, state: Any) -> bool:
        for value in (
            getattr(event, "time_fired", None),
            getattr(state, "last_changed", None),
        ):
            if isinstance(value, datetime):
                try:
                    if value < self._started_at:
                        return True
                except TypeError:
                    # A timestamp lacking timezone data cannot establish freshness.
                    return True
        return False

    @callback
    def _state_changed(self, event: Any) -> None:
        if self._closed_monitor:
            return
        entity_id = event.data.get("entity_id")
        if entity_id not in self._active_states:
            return
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if self._predates_command(event, new_state):
            return
        old = getattr(old_state, "state", None)
        new = getattr(new_state, "state", None)
        if old not in ("on", "off") or new not in ("on", "off"):
            self._finish("feedback_unavailable")
            return
        if old == new:
            return
        if old != self._states[entity_id]:
            # Missing or reordered changes cannot safely establish a new edge.
            self._finish("feedback_unavailable")
            return
        now = self._loop.time()
        if not self._motion_seen and now >= self._reaction_deadline:
            self._finish("movement_unconfirmed")
            return
        if (
            self._motion_seen
            and self.goal != "movement"
            and now >= self._travel_deadline
        ):
            self._finish("target_unconfirmed")
            return
        self._states[entity_id] = new
        if (
            entity_id == self._movement
            and self._is_active(entity_id)
            and not self._motion_seen
        ):
            self._motion_seen = True
            self._cancel_timer("_reaction_timer")
            if self.goal != "movement":
                self._travel_deadline = now + self._travel_timeout
                self._travel_timer = self._loop.call_at(
                    self._travel_deadline, self._travel_expired
                )
        target = self._open if self.goal == "open" else self._closed
        if self.goal != "movement" and entity_id == target:
            self._target_seen = self._is_active(target)
        self._evaluate()

    def _evaluate(self) -> None:
        if self._is_active(self._open) and self._is_active(self._closed):
            self._cancel_timer("_completion_timer")
            if self._overlap_timer is None:
                self._overlap_timer = self._loop.call_later(
                    SETTLE_SECONDS, self._overlap_expired
                )
            return
        self._cancel_timer("_overlap_timer")
        if not self._motion_seen:
            return
        if self.goal == "movement":
            self._finish("motion_confirmed", completed=True)
            return
        target = self._open if self.goal == "open" else self._closed
        if (
            self._target_seen
            and self._is_active(target)
            and not self._is_active(self._movement)
        ):
            if self._completion_timer is None:
                self._completion_timer = self._loop.call_later(
                    SETTLE_SECONDS, self._position_settled
                )
        else:
            self._cancel_timer("_completion_timer")

    @callback
    def _reaction_expired(self) -> None:
        self._finish("movement_unconfirmed")

    @callback
    def _travel_expired(self) -> None:
        self._finish("target_unconfirmed")

    @callback
    def _overlap_expired(self) -> None:
        self._finish("feedback_inconsistent")

    @callback
    def _position_settled(self) -> None:
        if self._loop.time() >= self._travel_deadline:
            self._finish("target_unconfirmed")
            return
        self._finish("opened" if self.goal == "open" else "closed", completed=True)

    def _finish(self, outcome: str, *, completed: bool = False) -> None:
        if self._closed_monitor:
            return
        if self._future.done():
            self.close()
            return
        self._future.set_result(FeedbackResult(outcome, self._motion_seen, completed))
        self.close()

    async def async_wait(self) -> FeedbackResult:
        """Return the result, removing listeners and timers even on cancellation."""
        if self._future is None:
            raise RuntimeError("Feedback monitor has not been started")
        try:
            return await self._future
        finally:
            self.close()

    def _cancel_timer(self, name: str) -> None:
        timer = getattr(self, name)
        if timer is not None:
            timer.cancel()
            setattr(self, name, None)

    def close(self) -> None:
        """Release all callbacks; safe before start, after completion, or twice."""
        self._closed_monitor = True
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        for name in (
            "_reaction_timer",
            "_travel_timer",
            "_overlap_timer",
            "_completion_timer",
        ):
            self._cancel_timer(name)
        if self._future is not None and not self._future.done():
            self._future.cancel()
