"""Private, opt-in arrival rules for authenticated Companion App users."""

from __future__ import annotations

import asyncio
import logging
import math
import time
from datetime import datetime
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store

from .arrival_targets import PRIMARY, dispatch, targets, valid_selection
from .const import CONF_ACCESS_NAME, CONF_ENTITY_ID, CONF_SERVICE

_LOGGER = logging.getLogger(__name__)


def phones(hass, user_id):
    """Use registration ownership, never display names or client supplied sensors."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    result = {}
    for entry in hass.config_entries.async_entries("mobile_app"):
        if entry.data.get("user_id") != user_id or entry.disabled_by:
            continue
        entities = [
            e
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
            if not e.disabled_by and e.platform == "mobile_app"
        ]
        for tracker in entities:
            if tracker.domain != "device_tracker":
                continue
            related = [
                e for e in entities if e.device_id and e.device_id == tracker.device_id
            ]
            result[entry.entry_id] = {
                "name": entry.title,
                "tracker": tracker.entity_id,
                "auto": next(
                    (
                        e.entity_id
                        for e in related
                        if e.domain == "binary_sensor"
                        and e.unique_id.endswith("_android_auto")
                    ),
                    None,
                ),
                "notify": next(
                    (e.entity_id for e in related if e.domain == "notify"), None
                ),
            }
    return result


def position(state, zone, now):
    """Classify a precise GPS report, leaving a neutral band near the boundary."""
    if (
        not state
        or not zone
        or state.state in ("unknown", "unavailable")
        or zone.state in ("unknown", "unavailable")
    ):
        return None
    attrs = state.attributes
    if (
        attrs.get("source_type") != "gps"
        or attrs.get("restored")
        or not 0 <= now - state.last_updated.timestamp() <= 120
    ):
        return None
    try:
        lat, lon, other_lat, other_lon = [
            math.radians(float(a[k]))
            for a in (attrs, zone.attributes)
            for k in ("latitude", "longitude")
        ]
        accuracy = float(attrs["gps_accuracy"])
        radius = float(zone.attributes["radius"])
        if not (
            0 < accuracy <= min(50, radius / 2)
            and math.isfinite(radius)
            and max(abs(lat), abs(other_lat)) <= math.pi / 2
            and max(abs(lon), abs(other_lon)) <= math.pi
        ):
            return None
        a = (
            math.sin((lat - other_lat) / 2) ** 2
            + math.cos(lat) * math.cos(other_lat) * math.sin((lon - other_lon) / 2) ** 2
        )
        distance = 12742000 * math.asin(math.sqrt(a))
    except (ValueError, TypeError, KeyError, OverflowError):
        return None
    if distance > radius + accuracy:
        return "outside"
    return "inside" if distance < radius - accuracy else "edge"


def in_window(start, end, minute):
    return start <= minute < end if start < end else minute >= start or minute < end


class Arrivals:
    """One access point. No resident state is exposed by the guest HTTP server."""

    def __init__(self, hass, runtime):
        self.hass = hass
        self.runtime = runtime
        self.config = runtime.config
        self.store = Store(hass, 1, f"gate_pass.arrivals.{runtime.entry_id}")
        self.rules: dict[str, Any] = {}
        self.lock = asyncio.Lock()
        self.listeners = {}
        self.armed = {}
        self.closed = False
        self.last = 0

    def allowed(self, uid):
        return bool(
            uid
            and not self.closed
            and uid in self.config.get("resident_user_ids", [])
            and self.config.get("arrival_zone")
            and self.config.get(CONF_SERVICE)
            in ("cover.open_cover", "button.press", "input_button.press")
            and self.config.get("feedback_goal") != "closed"
        )

    async def load(self):
        data = await self.store.async_load() or {}
        self.last = data.get("last", 0)
        if data.get("target") == self.target:
            self.rules = {
                uid: r
                for uid, r in data["rules"].items()
                if self.allowed(uid)
                and valid_selection(self.config, r.get("targets", [PRIMARY]))
            }
        await self.persist()
        for uid in self.rules:
            self.watch(uid)

    @property
    def target(self):
        return [
            self.config.get(k) for k in (CONF_ENTITY_ID, CONF_SERVICE, "arrival_zone")
        ]

    async def persist(self):
        await self.store.async_save(
            {"rules": self.rules, "target": self.target, "last": self.last}
        )

    def view(self, uid):
        if not self.allowed(uid):
            raise PermissionError
        devices = phones(self.hass, uid)
        return {
            "config_entry_id": self.runtime.entry_id,
            "name": self.config[CONF_ACCESS_NAME],
            "zone": self.config["arrival_zone"],
            "targets": targets(self.config),
            "devices": [
                {
                    "id": key,
                    "name": d["name"],
                    "auto": bool(d["auto"]),
                    "notify": bool(d["notify"]),
                }
                for key, d in devices.items()
            ],
            "rule": self.rules.get(uid, {}),
            "last_attempt": self.rules.get(uid, {}).get("attempt"),
        }

    async def save(self, uid, rule):
        async with self.lock:
            if not self.allowed(uid):
                raise PermissionError
            if not valid_selection(self.config, rule.get("targets", [PRIMARY])):
                raise ValueError("Invalid arrival targets")
            if "targets" not in rule and self.rules.get(uid, {}).get(
                "targets", [PRIMARY]
            ) != [PRIMARY]:
                raise ValueError(
                    "Reload the arrival card to confirm the selected targets"
                )
            device = phones(self.hass, uid).get(rule["phone"])
            if rule["enabled"] and (
                not device
                or (rule["android_auto"] and not device["auto"])
                or (rule["notify"] and not device["notify"])
            ):
                raise ValueError("Check Companion App and Android Auto sensors")
            old = self.rules
            self.rules = {
                **old,
                uid: {**rule, "attempt": old.get(uid, {}).get("attempt", 0)},
            }
            try:
                await self.persist()
            except BaseException:
                self.rules = old
                raise
            self.watch(uid)

    def watch(self, uid):
        if uid in self.listeners:
            self.listeners.pop(uid)()
        self.armed.pop(uid, None)
        rule = self.rules[uid]
        if not rule["enabled"] or self.closed:
            return
        device = phones(self.hass, uid).get(rule["phone"])
        if not device:
            return
        tracker = device["tracker"]

        @callback
        def changed(event):
            if self.closed or rule is not self.rules.get(uid):
                return
            zone = self.hass.states.get(self.config["arrival_zone"])
            state = event.data["new_state"]
            now = time.time()
            where = position(state, zone, now)
            if where == "outside":
                self.armed[uid] = now
            elif where != "edge":
                since = self.armed.pop(uid, None)
                if where == "inside" and since is not None and 0 <= now - since <= 1800:
                    self.hass.async_create_task(self.arrive(uid, rule, tracker))

        self.listeners[uid] = async_track_state_change_event(
            self.hass, [tracker], changed
        )

    async def arrive(self, uid, rule, tracker):
        async with self.lock:
            user = await self.hass.auth.async_get_user(uid)
            if (
                not user
                or not user.is_active
                or not self.allowed(uid)
                or self.rules.get(uid) is not rule
                or not rule["enabled"]
            ):
                return
            device = phones(self.hass, uid).get(rule["phone"])
            now = time.time()
            if (
                not device
                or device["tracker"] != tracker
                or now - self.last < 60
                or now - rule.get("attempt", 0) < rule["cooldown"] * 60
            ):
                return
            if (
                position(
                    self.hass.states.get(tracker),
                    self.hass.states.get(self.config["arrival_zone"]),
                    now,
                )
                != "inside"
            ):
                return
            if rule["android_auto"] and (
                not device["auto"]
                or not self.hass.states.is_state(device["auto"], "on")
            ):
                return
            from zoneinfo import ZoneInfo

            minute = datetime.fromtimestamp(
                now, ZoneInfo(self.hass.config.time_zone)
            ).strftime("%H:%M")
            if not in_window(rule["start"], rule["end"], minute):
                return
            self.last = rule["attempt"] = now
            await self.persist()
            if self.closed:
                return
            selected = rule.get("targets", [PRIMARY])
            results = await dispatch(self.hass, self.runtime, selected)
            outcome = next(iter(results.values())) if len(results) == 1 else "multiple"
            names = targets(self.config)
            self.hass.bus.async_fire(
                "gate_pass_arrival",
                {
                    "config_entry_id": self.runtime.entry_id,
                    "user_id": uid,
                    "outcome": outcome,
                    "results": results,
                },
            )
            if rule["notify"] and device["notify"]:
                try:
                    await self.hass.services.async_call(
                        "notify",
                        "send_message",
                        {
                            "entity_id": device["notify"],
                            "message": "\n".join(
                                f"{names.get(k, k)} · {v}" for k, v in results.items()
                            ),
                        },
                        blocking=True,
                    )
                except Exception:
                    _LOGGER.exception("Resident notification failed")

    async def close(self):
        self.closed = True
        for remove in self.listeners.values():
            remove()
        self.listeners.clear()
        async with self.lock:
            pass
