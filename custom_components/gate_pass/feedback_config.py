"""Normalize administrator-only gate feedback settings."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from .const import (
    CONF_CLOSED_ACTIVE_STATE,
    CONF_CLOSED_ENTITY_ID,
    CONF_ENTITY_ID,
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

FEEDBACK_ENTITY_KEYS = (
    CONF_MOVEMENT_ENTITY_ID,
    CONF_OPEN_ENTITY_ID,
    CONF_CLOSED_ENTITY_ID,
)
FEEDBACK_KEYS = (
    *FEEDBACK_ENTITY_KEYS,
    CONF_MOVEMENT_ACTIVE_STATE,
    CONF_OPEN_ACTIVE_STATE,
    CONF_CLOSED_ACTIVE_STATE,
    CONF_FEEDBACK_GOAL,
    CONF_MOVEMENT_TIMEOUT,
    CONF_TRAVEL_TIMEOUT,
)
_ENTITY_PATTERN = re.compile(r"binary_sensor\.[a-z0-9_]+")


def normalize_feedback_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Return complete feedback options, including explicit cleared entities.

    Empty entity strings deliberately override older config-entry data when an
    administrator removes sensors in the options flow.
    """
    result: dict[str, Any] = {}
    for key in FEEDBACK_ENTITY_KEYS:
        value = config.get(key)
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise vol.Invalid("invalid_feedback_entity", path=[key])
        value = value.strip().lower()
        if value and not _ENTITY_PATTERN.fullmatch(value):
            raise vol.Invalid("invalid_feedback_entity", path=[key])
        result[key] = value

    for key, default in (
        (CONF_MOVEMENT_ACTIVE_STATE, DEFAULT_MOVEMENT_ACTIVE_STATE),
        (CONF_OPEN_ACTIVE_STATE, DEFAULT_OPEN_ACTIVE_STATE),
        (CONF_CLOSED_ACTIVE_STATE, DEFAULT_CLOSED_ACTIVE_STATE),
    ):
        value = config.get(key, default)
        if not isinstance(value, str) or value.strip().lower() not in {"on", "off"}:
            raise vol.Invalid("invalid_feedback_state", path=[key])
        result[key] = value.strip().lower()

    goal = config.get(CONF_FEEDBACK_GOAL, DEFAULT_FEEDBACK_GOAL)
    if not isinstance(goal, str) or goal not in {"movement", "open", "closed"}:
        raise vol.Invalid("invalid_feedback_goal", path=[CONF_FEEDBACK_GOAL])
    result[CONF_FEEDBACK_GOAL] = goal

    for key, default, maximum in (
        (CONF_MOVEMENT_TIMEOUT, DEFAULT_MOVEMENT_TIMEOUT, 120),
        (CONF_TRAVEL_TIMEOUT, DEFAULT_TRAVEL_TIMEOUT, 600),
    ):
        value = config.get(key, default)
        try:
            seconds = float(value)
        except (TypeError, ValueError, OverflowError) as err:
            raise vol.Invalid("invalid_feedback_timeout", path=[key]) from err
        if (
            isinstance(value, bool)
            or not math.isfinite(seconds)
            or not 1 <= seconds <= maximum
        ):
            raise vol.Invalid("invalid_feedback_timeout", path=[key])
        result[key] = seconds

    entity_ids = [result[key] for key in FEEDBACK_ENTITY_KEYS if result[key]]
    if len(set(entity_ids)) != len(entity_ids) or (
        str(config.get(CONF_ENTITY_ID, "")).strip().lower() in entity_ids
    ):
        raise vol.Invalid("duplicate_feedback_entities")
    if bool(result[CONF_OPEN_ENTITY_ID]) != bool(result[CONF_CLOSED_ENTITY_ID]):
        raise vol.Invalid("feedback_endpoints_required")
    if not result[CONF_MOVEMENT_ENTITY_ID] and (entity_ids or goal != "movement"):
        raise vol.Invalid("feedback_movement_required", path=[CONF_MOVEMENT_ENTITY_ID])
    if goal != "movement" and not result[CONF_OPEN_ENTITY_ID]:
        raise vol.Invalid("feedback_endpoints_required")
    return result
