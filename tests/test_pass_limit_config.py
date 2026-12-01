"""Validate and preserve independent access-point and creator link caps."""

import json
from pathlib import Path

import pytest
import voluptuous as vol

from custom_components.gate_pass.const import (
    CONF_CREATOR_MAX_ACTIVE_PASSES,
    CONF_MAX_ACTIVE_PASSES,
    DEFAULT_CREATOR_MAX_ACTIVE_PASSES,
    DEFAULT_MAX_ACTIVE_PASSES,
    MAX_ACTIVE_PASSES,
)

from .test_feedback_config import base_config, make_flow
from .test_feedback_config import flow_module as flow_module  # noqa: PLC0414

LIMIT_FIELDS = (
    (CONF_MAX_ACTIVE_PASSES, DEFAULT_MAX_ACTIVE_PASSES, "invalid_max_active_passes"),
    (
        CONF_CREATOR_MAX_ACTIVE_PASSES,
        DEFAULT_CREATOR_MAX_ACTIVE_PASSES,
        "invalid_creator_max_active_passes",
    ),
)


def test_legacy_config_receives_bounded_defaults(flow_module):
    result = flow_module._validate(base_config())
    assert result[CONF_MAX_ACTIVE_PASSES] == 100
    assert result[CONF_CREATOR_MAX_ACTIVE_PASSES] == 20
    assert type(result[CONF_MAX_ACTIVE_PASSES]) is int
    assert type(result[CONF_CREATOR_MAX_ACTIVE_PASSES]) is int


@pytest.mark.parametrize("value", [1, 1.0, 100.0, MAX_ACTIVE_PASSES])
@pytest.mark.parametrize("field,default,reason", LIMIT_FIELDS)
def test_whole_number_limits_normalize_to_integers(
    flow_module, field, default, reason, value
):
    result = flow_module._validate(base_config(**{field: value}))
    assert result[field] == int(value)
    assert type(result[field]) is int


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        0,
        -1,
        1.5,
        float("nan"),
        float("inf"),
        -float("inf"),
        MAX_ACTIVE_PASSES + 1,
        10**400,
        "100",
        None,
        [],
    ],
)
@pytest.mark.parametrize("field,default,reason", LIMIT_FIELDS)
def test_invalid_limits_are_rejected_without_truncation_or_overflow(
    flow_module, field, default, reason, value
):
    with pytest.raises(vol.Invalid, match=reason):
        flow_module._validate(base_config(**{field: value}))


def test_creator_limit_may_exceed_smaller_access_point_cap(flow_module):
    # Each limit is independently configurable; the runtime enforces both.
    result = flow_module._validate(
        base_config(max_active_passes=5, creator_max_active_passes=20)
    )
    assert result[CONF_MAX_ACTIVE_PASSES] == 5
    assert result[CONF_CREATOR_MAX_ACTIVE_PASSES] == 20


@pytest.mark.parametrize("options", [False, True])
async def test_setup_and_options_expose_integer_caps_and_current_values(
    flow_module, options
):
    current = base_config(max_active_passes=80, creator_max_active_passes=12)
    flow = make_flow(flow_module, options=options, config=current)
    form = await (flow.async_step_init() if options else flow.async_step_user())
    fields = {
        key.schema: (key, selector)
        for key, selector in form["data_schema"].schema.items()
    }
    for field, default, _ in LIMIT_FIELDS:
        key, selector = fields[field]
        assert key.default() == (current[field] if options else default)
        assert selector.config["min"] == 1
        assert selector.config["max"] == MAX_ACTIVE_PASSES
        assert selector.config["step"] == 1


@pytest.mark.parametrize("options", [False, True])
async def test_setup_and_options_save_integral_caps(flow_module, options):
    flow = make_flow(flow_module, options=options, config=base_config())
    submission = base_config(max_active_passes=50.0, creator_max_active_passes=7.0)
    first = await (
        flow.async_step_init(submission)
        if options
        else flow.async_step_user(submission)
    )
    assert first["step_id"] == "feedback"
    result = await flow.async_step_feedback({})
    assert result["type"] == "create_entry"
    assert result["data"][CONF_MAX_ACTIVE_PASSES] == 50
    assert result["data"][CONF_CREATOR_MAX_ACTIVE_PASSES] == 7
    assert type(result["data"][CONF_MAX_ACTIVE_PASSES]) is int


async def test_action_selection_preserves_both_caps(flow_module):
    flow = make_flow(
        flow_module, services={"cover": {"open_cover": {}, "close_cover": {}}}
    )
    first = await flow.async_step_user(
        base_config(
            entity_id="cover.gate",
            service="cover.open_cover",
            max_active_passes=60,
            creator_max_active_passes=6,
        )
    )
    assert first["step_id"] == "action"
    assert (await flow.async_step_action({"service": "cover.open_cover"}))[
        "step_id"
    ] == "feedback"
    result = await flow.async_step_feedback({})
    assert result["data"][CONF_MAX_ACTIVE_PASSES] == 60
    assert result["data"][CONF_CREATOR_MAX_ACTIVE_PASSES] == 6


@pytest.mark.parametrize("options", [False, True])
@pytest.mark.parametrize("field,default,reason", LIMIT_FIELDS)
async def test_invalid_cap_error_points_to_the_correct_form_field(
    flow_module, options, field, default, reason
):
    flow = make_flow(flow_module, options=options, config=base_config())
    submission = base_config(**{field: 2.5})
    result = await (
        flow.async_step_init(submission)
        if options
        else flow.async_step_user(submission)
    )
    assert result["type"] == "form"
    assert result["step_id"] == ("init" if options else "user")
    assert result["errors"] == {field: reason}


def test_limit_labels_validation_and_service_errors_are_localized():
    root = Path(__file__).parents[1] / "custom_components/gate_pass/translations"
    for language in ("en", "de"):
        content = json.loads((root / f"{language}.json").read_text())
        for flow_type, step in (("config", "user"), ("options", "init")):
            for field, _, reason in LIMIT_FIELDS:
                assert content[flow_type]["step"][step]["data"][field]
                assert content[flow_type]["step"][step]["data_description"][field]
                assert content[flow_type]["error"][reason]
        for reason in ("access_point_limit", "creator_limit"):
            message = content["exceptions"][reason]["message"]
            assert "{limit}" in message
            assert "7" in message.format(limit="7")
