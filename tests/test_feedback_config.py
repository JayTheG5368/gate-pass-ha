"""Validate gate feedback settings and setup/options flow persistence."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import voluptuous as vol

from custom_components.gate_pass.const import (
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
)
from custom_components.gate_pass.feedback_config import (
    FEEDBACK_ENTITY_KEYS,
    FEEDBACK_KEYS,
    normalize_feedback_config,
)


def configured_feedback(**overrides):
    """Independent contacts with individually selected raw polarities."""
    return {
        CONF_MOVEMENT_ENTITY_ID: "binary_sensor.gate_moving",
        CONF_MOVEMENT_ACTIVE_STATE: "off",
        CONF_OPEN_ENTITY_ID: "binary_sensor.gate_open",
        CONF_OPEN_ACTIVE_STATE: "on",
        CONF_CLOSED_ENTITY_ID: "binary_sensor.gate_closed",
        CONF_CLOSED_ACTIVE_STATE: "off",
        CONF_FEEDBACK_GOAL: "open",
        CONF_MOVEMENT_TIMEOUT: 12,
        CONF_TRAVEL_TIMEOUT: 90,
        **overrides,
    }


def test_legacy_config_keeps_feedback_disabled():
    result = normalize_feedback_config({CONF_ENTITY_ID: "button.gate"})
    assert all(result[key] == "" for key in FEEDBACK_ENTITY_KEYS)
    assert result[CONF_FEEDBACK_GOAL] == "movement"
    assert result[CONF_MOVEMENT_TIMEOUT] == 10
    assert result[CONF_TRAVEL_TIMEOUT] == 60


def test_independent_polarities_and_timers_survive_serialization():
    config = configured_feedback()
    assert json.loads(json.dumps(normalize_feedback_config(config))) == config


def test_sensor_ids_normalize_without_deriving_polarity_from_names():
    result = normalize_feedback_config(
        {
            CONF_MOVEMENT_ENTITY_ID: " Binary_Sensor.Not_Moving ",
            CONF_MOVEMENT_ACTIVE_STATE: " OFF ",
        }
    )
    assert result[CONF_MOVEMENT_ENTITY_ID] == "binary_sensor.not_moving"
    assert result[CONF_MOVEMENT_ACTIVE_STATE] == "off"


@pytest.mark.parametrize(
    "value",
    [
        "sensor.gate",
        "button.gate",
        "binary_sensor.",
        "binary_sensor.bad state",
        42,
        ["binary_sensor.gate"],
    ],
)
def test_feedback_entities_must_be_single_binary_sensors(value):
    with pytest.raises(vol.Invalid, match="invalid_feedback_entity"):
        normalize_feedback_config({CONF_MOVEMENT_ENTITY_ID: value})


@pytest.mark.parametrize(
    "key",
    [CONF_MOVEMENT_ACTIVE_STATE, CONF_OPEN_ACTIVE_STATE, CONF_CLOSED_ACTIVE_STATE],
)
@pytest.mark.parametrize("value", ["open", "closed", "active", "unknown", True, None])
def test_only_raw_on_off_polarities_are_accepted(key, value):
    with pytest.raises(vol.Invalid, match="invalid_feedback_state"):
        normalize_feedback_config(configured_feedback(**{key: value}))


@pytest.mark.parametrize("goal", ["open", "closed"])
def test_directed_goal_requires_both_end_contacts(goal):
    with pytest.raises(vol.Invalid, match="feedback_endpoints_required"):
        normalize_feedback_config(
            {CONF_MOVEMENT_ENTITY_ID: "binary_sensor.moving", CONF_FEEDBACK_GOAL: goal}
        )


@pytest.mark.parametrize("endpoint", [CONF_OPEN_ENTITY_ID, CONF_CLOSED_ENTITY_ID])
def test_single_end_contact_rejected_even_for_movement_goal(endpoint):
    with pytest.raises(vol.Invalid, match="feedback_endpoints_required"):
        normalize_feedback_config(
            {
                CONF_MOVEMENT_ENTITY_ID: "binary_sensor.moving",
                endpoint: "binary_sensor.end",
            }
        )


def test_end_contacts_without_movement_sensor_rejected():
    with pytest.raises(vol.Invalid, match="feedback_movement_required"):
        normalize_feedback_config(configured_feedback(movement_entity_id=""))


@pytest.mark.parametrize("value", ["opening", "on", "", None])
def test_unknown_goal_rejected(value):
    with pytest.raises(vol.Invalid, match="invalid_feedback_goal"):
        normalize_feedback_config(configured_feedback(feedback_goal=value))


@pytest.mark.parametrize(
    "key,maximum", [(CONF_MOVEMENT_TIMEOUT, 120), (CONF_TRAVEL_TIMEOUT, 600)]
)
@pytest.mark.parametrize(
    "value", [0, -1, float("nan"), float("inf"), "not a number", None, True]
)
def test_invalid_timeouts_rejected(key, maximum, value):
    with pytest.raises(vol.Invalid, match="invalid_feedback_timeout"):
        normalize_feedback_config(configured_feedback(**{key: value}))
    with pytest.raises(vol.Invalid, match="invalid_feedback_timeout"):
        normalize_feedback_config(configured_feedback(**{key: maximum + 1}))


@pytest.mark.parametrize(
    "key", [CONF_OPEN_ENTITY_ID, CONF_CLOSED_ENTITY_ID, CONF_ENTITY_ID]
)
def test_shared_sensor_or_actuator_entity_rejected(key):
    with pytest.raises(vol.Invalid, match="duplicate_feedback_entities"):
        normalize_feedback_config(
            configured_feedback(**{key: "binary_sensor.gate_moving"})
        )


@pytest.fixture
def flow_module(monkeypatch):
    """Load the real flow with isolated HA form adapters, without global leaks."""

    class Flow:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

        def async_show_form(self, **kwargs):
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs):
            return {"type": "create_entry", **kwargs}

    class Selector:
        def __init__(self, config=None):
            self.config = config

        def __call__(self, value):
            return value

    entries = ModuleType("homeassistant.config_entries")
    entries.ConfigFlow = Flow
    entries.OptionsFlow = Flow
    entries.ConfigFlowResult = dict
    entries.ConfigEntry = SimpleNamespace
    selectors = ModuleType("homeassistant.helpers.selector")
    for kind in ("Text", "Entity", "Number", "Select", "Boolean"):
        setattr(selectors, f"{kind}Selector", Selector)
        setattr(selectors, f"{kind}SelectorConfig", dict)
    selectors.SelectOptionDict = dict
    selectors.SelectSelectorMode = SimpleNamespace(DROPDOWN="dropdown")
    selectors.NumberSelectorMode = SimpleNamespace(BOX="box")
    monkeypatch.setitem(sys.modules, entries.__name__, entries)
    monkeypatch.setitem(sys.modules, selectors.__name__, selectors)
    monkeypatch.setattr(
        sys.modules["homeassistant"], "config_entries", entries, raising=False
    )
    monkeypatch.setattr(
        sys.modules["homeassistant.helpers"], "selector", selectors, raising=False
    )
    monkeypatch.setattr(
        sys.modules["homeassistant.core"], "callback", lambda fn: fn, raising=False
    )
    path = Path(__file__).parents[1] / "custom_components/gate_pass/config_flow.py"
    name = "custom_components.gate_pass._feedback_flow_test"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_flow(flow_module, *, options=False, config=None, services=None):
    """Wire selectors and registered entity-only actions for the flow."""
    flow = (
        flow_module.GatePassOptionsFlow()
        if options
        else flow_module.GatePassConfigFlow()
    )
    registered = services or {"button": {"press": {}}}
    flow.hass = SimpleNamespace(
        config=SimpleNamespace(language="en"),
        services=SimpleNamespace(
            async_services_for_domain=lambda domain: registered.get(domain, {})
        ),
        auth=SimpleNamespace(async_get_users=AsyncMock(return_value=[])),
    )
    if options:
        flow.config_entry = SimpleNamespace(data=config or {}, options={})
    return flow


def base_config(**overrides):
    return {
        "access_name": "Gate",
        "action_label": "Open",
        "entity_id": "button.gate",
        "service": "button.press",
        "guest_port": 8922,
        "default_duration_hours": 1,
        "default_max_uses": 1,
        **overrides,
    }


async def test_setup_can_finish_without_enabling_feedback(flow_module):
    flow = make_flow(flow_module)
    first = await flow.async_step_user(base_config())
    assert first["step_id"] == "feedback"
    result = await flow.async_step_feedback(first["data_schema"]({}))
    assert result["type"] == "create_entry"
    assert result["title"] == "Gate"
    assert result["data"][CONF_MOVEMENT_ENTITY_ID] == ""
    assert result["data"]["service"] == "button.press"


async def test_action_selection_keeps_feedback_as_final_step(flow_module):
    flow = make_flow(
        flow_module, services={"cover": {"open_cover": {}, "close_cover": {}}}
    )
    first = await flow.async_step_user(
        base_config(entity_id="cover.gate", service="cover.open_cover")
    )
    assert first["step_id"] == "action"
    assert not first["last_step"]
    second = await flow.async_step_action({"service": "cover.open_cover"})
    assert second["step_id"] == "feedback"
    result = await flow.async_step_feedback(configured_feedback())
    assert result["data"][CONF_FEEDBACK_GOAL] == "open"
    assert result["data"]["service"] == "cover.open_cover"


async def test_options_preserve_independent_sensor_configuration(flow_module):
    config = base_config(**configured_feedback())
    flow = make_flow(flow_module, options=True, config=config)
    form = await flow.async_step_init(base_config())
    assert form["step_id"] == "feedback"
    fields = {key.schema: key for key in form["data_schema"].schema}
    assert (
        fields[CONF_OPEN_ENTITY_ID].description["suggested_value"]
        == config[CONF_OPEN_ENTITY_ID]
    )
    result = await flow.async_step_feedback(configured_feedback())
    assert result["title"] == ""
    assert {key: result["data"][key] for key in FEEDBACK_KEYS} == configured_feedback()


async def test_options_can_clear_sensors_inherited_from_entry_data(flow_module):
    config = base_config(**configured_feedback())
    flow = make_flow(flow_module, options=True, config=config)
    form = await flow.async_step_init(base_config())
    # Clearing optional selectors omits their keys. Suggested values must not be
    # inserted as schema defaults, or removed sensors would silently come back.
    submission = form["data_schema"]({CONF_FEEDBACK_GOAL: "movement"})
    assert not any(key in submission for key in FEEDBACK_ENTITY_KEYS)
    result = await flow.async_step_feedback(submission)
    merged = {**config, **result["data"]}
    assert all(merged[key] == "" for key in FEEDBACK_ENTITY_KEYS)


async def test_feedback_validation_stays_on_form_with_localized_error(flow_module):
    flow = make_flow(flow_module)
    await flow.async_step_user(base_config())
    result = await flow.async_step_feedback(
        configured_feedback(movement_active_state="open")
    )
    assert result["type"] == "form"
    assert result["errors"] == {CONF_MOVEMENT_ACTIVE_STATE: "invalid_feedback_state"}


def test_feedback_translations_cover_every_field_and_validation_reason():
    root = Path(__file__).parents[1] / "custom_components/gate_pass/translations"
    for language in ("en", "de"):
        content = json.loads((root / f"{language}.json").read_text())
        for flow_type in ("config", "options"):
            assert set(FEEDBACK_KEYS) == set(
                content[flow_type]["step"]["feedback"]["data"]
            )
            assert all(
                key in content[flow_type]["error"]
                for key in (
                    "invalid_feedback_entity",
                    "invalid_feedback_state",
                    "invalid_feedback_goal",
                    "invalid_feedback_timeout",
                    "duplicate_feedback_entities",
                    "feedback_endpoints_required",
                    "feedback_movement_required",
                )
            )


@pytest.mark.parametrize("options", [True, False])
async def test_extra_covers_are_private_and_guarded(flow_module, options):
    flow = make_flow(flow_module, options=options)
    step = flow.async_step_init if options else flow.async_step_user
    first = await step(base_config(arrival_covers=["cover.left", "cover.right"]))
    result = await flow.async_step_feedback(first["data_schema"]({}))
    assert result["step_id"] == "arrival_cover"
    for name in ("left", "right"):
        if name == "right":
            duplicate = await flow.async_step_arrival_cover(
                {"name": name, "closed_sensor": "binary_sensor.left"}
            )
            assert duplicate["errors"]["base"] == "invalid_arrival_cover"
        result = await flow.async_step_arrival_cover(
            {"name": name, "closed_sensor": "binary_sensor." + name}
        )
    assert result["type"] == "create_entry"
    assert result["data"]["entity_id"] == "button.gate"
    assert len(result["data"]["arrival_guards"]) == 2
