"""Private, administrator-selected covers for a resident arrival."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from .const import CONF_ACCESS_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)
PRIMARY = "primary"


def targets(config):
    """Expose stable IDs and display names, never accept service names from clients."""
    return {
        PRIMARY: config[CONF_ACCESS_NAME],
        **{
            entity: guard["name"]
            for entity, guard in config.get("arrival_guards", {}).items()
        },
    }


def valid_selection(config, selected):
    return bool(
        selected
        and len(selected) == len(set(selected))
        and set(selected) <= targets(config).keys()
    )


def ready(hass, entity, guard):
    expected = {entity: "closed", guard["closed_sensor"]: "on"}
    expected.update({sensor: "off" for sensor in guard.get("blockers", [])})
    now = datetime.now(timezone.utc)
    for key, value in expected.items():
        state = hass.states.get(key)
        if (
            not state
            or state.state != value
            or state.attributes.get("restored")
            or (now - state.last_changed).total_seconds() < 3
        ):
            return False
        if key == entity and state.attributes.get("current_position", 0) != 0:
            return False
    return True


async def open_cover(hass, entity, guard):
    """Share the guest hardware lock. Never retry a potentially delivered command."""
    data = hass.data.setdefault(DOMAIN, {})
    busy = data.setdefault("busy_resources", set())
    last = data.setdefault("arrival_cover_attempts", {})
    resources = {entity, guard["closed_sensor"]}
    loop = asyncio.get_running_loop()
    if resources & busy or loop.time() - last.get(entity, -60) < 60:
        return "busy"
    if not ready(hass, entity, guard):
        return "blocked"
    busy.update(resources)
    last[entity] = loop.time()
    try:
        async with asyncio.timeout(8):
            await hass.services.async_call(
                "cover", "open_cover", {"entity_id": entity}, blocking=True
            )
    except Exception:
        _LOGGER.exception("Arrival command unconfirmed for %s", entity)
        return "unconfirmed"
    finally:
        busy.difference_update(resources)
    return "command_sent"


async def dispatch(hass, runtime, selected):
    """Submit each selected action independently without waiting for gate travel."""
    config = runtime.config
    if not valid_selection(config, selected):
        return {"error": "invalid_selection"}

    async def send(key):
        if key != PRIMARY:
            return await open_cover(hass, key, config["arrival_guards"][key])
        if any(
            not hass.states.is_state(sensor, "off")
            for sensor in config.get("arrival_blockers", [])
        ):
            return "blocked"
        return await runtime.server.async_arrival(runtime.entry_id)

    results = await asyncio.gather(
        *(send(key) for key in selected), return_exceptions=True
    )
    return {
        key: result if isinstance(result, str) else "unconfirmed"
        for key, result in zip(selected, results)
    }
