"""Config flow for Gate Pass HA."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .action_detection import action_services
from .const import (
    CONF_ACCESS_NAME,
    CONF_ACTION_LABEL,
    CONF_CLOSED_ACTIVE_STATE,
    CONF_CLOSED_ENTITY_ID,
    CONF_CREATOR_ALLOW_UNLIMITED_USES,
    CONF_CREATOR_MAX_ACTIVE_PASSES,
    CONF_CREATOR_MAX_DURATION_HOURS,
    CONF_CREATOR_MAX_USES,
    CONF_DEFAULT_DURATION_HOURS,
    CONF_DEFAULT_MAX_USES,
    CONF_ENTITY_ID,
    CONF_EXPOSE_LAST_USED_LABEL,
    CONF_FEEDBACK_GOAL,
    CONF_GUEST_PORT,
    CONF_LINK_CREATOR_USER_IDS,
    CONF_MAX_ACTIVE_PASSES,
    CONF_MOVEMENT_ACTIVE_STATE,
    CONF_MOVEMENT_ENTITY_ID,
    CONF_MOVEMENT_TIMEOUT,
    CONF_NOTIFICATION_EVENTS,
    CONF_NOTIFICATION_SERVICE,
    CONF_NOTIFICATION_SERVICES,
    CONF_OPEN_ACTIVE_STATE,
    CONF_OPEN_ENTITY_ID,
    CONF_PUBLIC_BASE_URL,
    CONF_SERVICE,
    CONF_TRAVEL_TIMEOUT,
    DEFAULT_ACCESS_NAME,
    DEFAULT_ACTION_LABEL,
    DEFAULT_CLOSED_ACTIVE_STATE,
    DEFAULT_CREATOR_ALLOW_UNLIMITED_USES,
    DEFAULT_CREATOR_MAX_ACTIVE_PASSES,
    DEFAULT_CREATOR_MAX_DURATION_HOURS,
    DEFAULT_CREATOR_MAX_USES,
    DEFAULT_DURATION_HOURS,
    DEFAULT_EXPOSE_LAST_USED_LABEL,
    DEFAULT_FEEDBACK_GOAL,
    DEFAULT_GUEST_PORT,
    DEFAULT_MAX_ACTIVE_PASSES,
    DEFAULT_MAX_USES,
    DEFAULT_MOVEMENT_ACTIVE_STATE,
    DEFAULT_MOVEMENT_TIMEOUT,
    DEFAULT_NOTIFICATION_EVENTS,
    DEFAULT_OPEN_ACTIVE_STATE,
    DEFAULT_TRAVEL_TIMEOUT,
    DOMAIN,
    MAX_ACTIVE_PASSES,
)
from .feedback_config import FEEDBACK_KEYS, normalize_feedback_config
from .permissions import normalize_user_ids
from .validation import (
    normalize_notification_events,
    normalize_notification_services,
    normalize_public_base_url,
    normalize_service,
    service_domain,
)


def _notification_service_options(
    hass: HomeAssistant, current: Mapping[str, Any]
) -> list[selector.SelectOptionDict]:
    """Build notification choices from currently registered HA services."""
    services = hass.services.async_services_for_domain("notify")
    values = {f"notify.{service}" for service in services if service != "send_message"}
    values.update(_configured_notification_services(current))

    options = []
    for service in sorted(values):
        name = service.removeprefix("notify.")
        if name.startswith("mobile_app_"):
            name = name.removeprefix("mobile_app_")
        friendly_name = name.replace("_", " ").strip().title() or service
        options.append(
            selector.SelectOptionDict(
                value=service,
                label=f"{friendly_name} ({service})",
            )
        )
    return options


def _configured_notification_services(current: Mapping[str, Any]) -> list[str]:
    """Return current services, including the pre-beta.2 single value."""
    configured = current.get(CONF_NOTIFICATION_SERVICES)
    if configured is None:
        configured = current.get(CONF_NOTIFICATION_SERVICE, "")
    if isinstance(configured, str):
        configured = [configured] if configured.strip() else []
    if not isinstance(configured, (list, tuple, set)):
        return []
    return [str(item).strip().lower() for item in configured if str(item).strip()]


def _notification_event_options(hass: HomeAssistant) -> list[selector.SelectOptionDict]:
    """Build localized lifecycle notification choices."""
    german = str(getattr(hass.config, "language", "en")).lower().startswith("de")
    labels = (
        {
            "created": "Zugang erstellt",
            "used": "Auslöseversuch",
            "revoked": "Zugang widerrufen",
        }
        if german
        else {
            "created": "Pass created",
            "used": "Access attempt",
            "revoked": "Pass revoked",
        }
    )
    return [
        selector.SelectOptionDict(value=value, label=label)
        for value, label in labels.items()
    ]


def _link_creator_options(
    users: list[Any], current: Mapping[str, Any]
) -> list[selector.SelectOptionDict]:
    """Build choices for active non-administrator Home Assistant users."""
    configured = set(normalize_user_ids(current.get(CONF_LINK_CREATOR_USER_IDS, [])))
    options: list[selector.SelectOptionDict] = []
    known_ids: set[str] = set()
    for user in users:
        user_id = str(getattr(user, "id", "")).strip()
        if not user_id:
            continue
        if user_id not in configured and (
            not bool(getattr(user, "is_active", False))
            or bool(getattr(user, "system_generated", False))
            or bool(getattr(user, "is_admin", False))
        ):
            continue
        name = str(getattr(user, "name", "")).strip() or user_id
        options.append(selector.SelectOptionDict(value=user_id, label=name))
        known_ids.add(user_id)

    for user_id in configured - known_ids:
        options.append(selector.SelectOptionDict(value=user_id, label=user_id))
    return sorted(options, key=lambda item: str(item["label"]).casefold())


def _matching_action_services(
    hass: HomeAssistant, entity_id: str, *, current_service: str = ""
) -> list[str]:
    """Return currently available entity-only actions for one entity domain."""
    domain = str(entity_id).strip().lower().partition(".")[0]
    available = hass.services.async_services_for_domain(domain) if domain else {}
    return action_services(entity_id, available, current_service=current_service)


def _action_schema(services: list[str], current_service: str = "") -> vol.Schema:
    """Build an action selector limited to the selected entity domain."""
    default = current_service if current_service in services else services[0]
    return vol.Schema(
        {
            vol.Required(CONF_SERVICE, default=default): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(value=service, label=service)
                        for service in services
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )
        }
    )


def _prepare_action_input(
    hass: HomeAssistant,
    user_input: dict[str, Any],
    *,
    current_service: str = "",
) -> tuple[dict[str, Any], list[str]]:
    """Validate base settings and resolve or request the matching action."""
    entity_id = str(user_input.get(CONF_ENTITY_ID, "")).strip().lower()
    services = _matching_action_services(
        hass, entity_id, current_service=current_service
    )
    if not services:
        raise vol.Invalid("no_compatible_service")

    selected = current_service if current_service in services else services[0]
    prepared = _validate({**user_input, CONF_SERVICE: selected})
    if len(services) > 1:
        prepared.pop(CONF_SERVICE, None)
    return prepared, services


def _schema(
    hass: HomeAssistant,
    current: Mapping[str, Any] | None = None,
    *,
    users: list[Any] | None = None,
) -> vol.Schema:
    """Build a frontend-serializable setup/options schema."""
    current = current or {}
    entity_default = current.get(CONF_ENTITY_ID)
    entity_key = (
        vol.Required(CONF_ENTITY_ID, default=entity_default)
        if entity_default
        else vol.Required(CONF_ENTITY_ID)
    )
    return vol.Schema(
        {
            vol.Required(
                CONF_ACCESS_NAME,
                default=current.get(CONF_ACCESS_NAME, DEFAULT_ACCESS_NAME),
            ): selector.TextSelector(),
            vol.Required(
                CONF_ACTION_LABEL,
                default=current.get(CONF_ACTION_LABEL, DEFAULT_ACTION_LABEL),
            ): selector.TextSelector(),
            entity_key: selector.EntitySelector(),
            vol.Required(
                CONF_GUEST_PORT,
                default=current.get(CONF_GUEST_PORT, DEFAULT_GUEST_PORT),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1024,
                    max=65535,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Optional(
                CONF_PUBLIC_BASE_URL,
                default=current.get(CONF_PUBLIC_BASE_URL, ""),
            ): selector.TextSelector(),
            vol.Required(
                CONF_MAX_ACTIVE_PASSES,
                default=current.get(CONF_MAX_ACTIVE_PASSES, DEFAULT_MAX_ACTIVE_PASSES),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=MAX_ACTIVE_PASSES,
                    step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Optional(
                "resident_user_ids", default=current.get("resident_user_ids", [])
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(value=u.id, label=u.name or u.id)
                        for u in users or []
                        if u.is_active and not u.system_generated
                    ],
                    multiple=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                "arrival_covers", default=current.get("arrival_covers", [])
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="cover", multiple=True)
            ),
            vol.Optional(
                "arrival_blockers", default=current.get("arrival_blockers", [])
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="binary_sensor", multiple=True)
            ),
            vol.Optional(
                "arrival_zone",
                description={"suggested_value": current.get("arrival_zone")},
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="zone")),
            vol.Optional(
                CONF_LINK_CREATOR_USER_IDS,
                default=normalize_user_ids(current.get(CONF_LINK_CREATOR_USER_IDS, [])),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_link_creator_options(users or [], current),
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    multiple=True,
                )
            ),
            vol.Required(
                CONF_CREATOR_MAX_ACTIVE_PASSES,
                default=current.get(
                    CONF_CREATOR_MAX_ACTIVE_PASSES, DEFAULT_CREATOR_MAX_ACTIVE_PASSES
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=MAX_ACTIVE_PASSES,
                    step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_CREATOR_MAX_DURATION_HOURS,
                default=current.get(
                    CONF_CREATOR_MAX_DURATION_HOURS,
                    DEFAULT_CREATOR_MAX_DURATION_HOURS,
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.1,
                    max=720,
                    step=0.1,
                    mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement="h",
                )
            ),
            vol.Required(
                CONF_CREATOR_MAX_USES,
                default=current.get(CONF_CREATOR_MAX_USES, DEFAULT_CREATOR_MAX_USES),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=1000,
                    step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_CREATOR_ALLOW_UNLIMITED_USES,
                default=current.get(
                    CONF_CREATOR_ALLOW_UNLIMITED_USES,
                    DEFAULT_CREATOR_ALLOW_UNLIMITED_USES,
                ),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_EXPOSE_LAST_USED_LABEL,
                default=current.get(
                    CONF_EXPOSE_LAST_USED_LABEL,
                    DEFAULT_EXPOSE_LAST_USED_LABEL,
                ),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_NOTIFICATION_SERVICES,
                default=_configured_notification_services(current),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_notification_service_options(hass, current),
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    custom_value=True,
                    multiple=True,
                )
            ),
            vol.Optional(
                CONF_NOTIFICATION_EVENTS,
                default=current.get(
                    CONF_NOTIFICATION_EVENTS, DEFAULT_NOTIFICATION_EVENTS
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_notification_event_options(hass),
                    multiple=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_DEFAULT_DURATION_HOURS,
                default=current.get(
                    CONF_DEFAULT_DURATION_HOURS, DEFAULT_DURATION_HOURS
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0.1,
                    max=720,
                    step=0.1,
                    mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement="h",
                )
            ),
            vol.Required(
                CONF_DEFAULT_MAX_USES,
                default=current.get(CONF_DEFAULT_MAX_USES, DEFAULT_MAX_USES),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0,
                    max=1000,
                    step=1,
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _feedback_schema(
    hass: HomeAssistant, current: Mapping[str, Any] | None = None
) -> vol.Schema:
    """Offer independent hardware feedback without expanding the main form."""
    current = current or {}
    german = str(getattr(hass.config, "language", "en")).lower().startswith("de")
    fields: dict[Any, Any] = {}
    for entity_key, state_key, default_state in (
        (
            CONF_MOVEMENT_ENTITY_ID,
            CONF_MOVEMENT_ACTIVE_STATE,
            DEFAULT_MOVEMENT_ACTIVE_STATE,
        ),
        (CONF_OPEN_ENTITY_ID, CONF_OPEN_ACTIVE_STATE, DEFAULT_OPEN_ACTIVE_STATE),
        (CONF_CLOSED_ENTITY_ID, CONF_CLOSED_ACTIVE_STATE, DEFAULT_CLOSED_ACTIVE_STATE),
    ):
        key = (
            vol.Optional(
                entity_key, description={"suggested_value": current[entity_key]}
            )
            if current.get(entity_key)
            else vol.Optional(entity_key)
        )
        fields[key] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="binary_sensor")
        )
        fields[
            vol.Required(state_key, default=current.get(state_key, default_state))
        ] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=["on", "off"],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )
    labels = (
        {
            "movement": "Torbewegung bestätigen",
            "open": "Vollständig geöffnet bestätigen",
            "closed": "Vollständig geschlossen bestätigen",
        }
        if german
        else {
            "movement": "Confirm gate movement",
            "open": "Confirm fully open",
            "closed": "Confirm fully closed",
        }
    )
    fields[
        vol.Required(
            CONF_FEEDBACK_GOAL,
            default=current.get(CONF_FEEDBACK_GOAL, DEFAULT_FEEDBACK_GOAL),
        )
    ] = selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=value, label=label)
                for value, label in labels.items()
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )
    for key, default, maximum in (
        (CONF_MOVEMENT_TIMEOUT, DEFAULT_MOVEMENT_TIMEOUT, 120),
        (CONF_TRAVEL_TIMEOUT, DEFAULT_TRAVEL_TIMEOUT, 600),
    ):
        fields[vol.Required(key, default=current.get(key, default))] = (
            selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=maximum,
                    step=1,
                    mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement="s",
                )
            )
        )
    return vol.Schema(fields)


def _normalize_active_pass_limit(value: Any, reason: str) -> int:
    """Accept only bounded integral numbers, including whole UI floats."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not 1 <= value <= MAX_ACTIVE_PASSES
        or value != int(value)
    ):
        raise vol.Invalid(reason)
    return int(value)


def _validate(user_input: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate submitted configuration."""
    result = dict(user_input)
    result.setdefault("arrival_zone", "")
    result.setdefault("arrival_covers", [])
    result.setdefault("arrival_blockers", [])
    covers = result["arrival_covers"]
    if (
        len(covers) != len(set(covers))
        or result[CONF_ENTITY_ID] in covers
        or any(not entity.startswith("cover.") for entity in covers)
    ):
        raise vol.Invalid("invalid_arrival")
    result.setdefault("resident_user_ids", [])
    result[CONF_ACCESS_NAME] = str(result[CONF_ACCESS_NAME]).strip()
    result[CONF_ACTION_LABEL] = str(result[CONF_ACTION_LABEL]).strip()
    result[CONF_ENTITY_ID] = str(result[CONF_ENTITY_ID]).strip().lower()
    result[CONF_SERVICE] = normalize_service(result[CONF_SERVICE])
    result[CONF_PUBLIC_BASE_URL] = normalize_public_base_url(
        result.get(CONF_PUBLIC_BASE_URL, "")
    )
    result[CONF_LINK_CREATOR_USER_IDS] = normalize_user_ids(
        result.get(CONF_LINK_CREATOR_USER_IDS, [])
    )
    for key, default, reason in (
        (
            CONF_MAX_ACTIVE_PASSES,
            DEFAULT_MAX_ACTIVE_PASSES,
            "invalid_max_active_passes",
        ),
        (
            CONF_CREATOR_MAX_ACTIVE_PASSES,
            DEFAULT_CREATOR_MAX_ACTIVE_PASSES,
            "invalid_creator_max_active_passes",
        ),
    ):
        result[key] = _normalize_active_pass_limit(result.get(key, default), reason)
    result[CONF_CREATOR_MAX_DURATION_HOURS] = float(
        result.get(
            CONF_CREATOR_MAX_DURATION_HOURS,
            DEFAULT_CREATOR_MAX_DURATION_HOURS,
        )
    )
    result[CONF_CREATOR_MAX_USES] = int(
        result.get(CONF_CREATOR_MAX_USES, DEFAULT_CREATOR_MAX_USES)
    )
    result[CONF_CREATOR_ALLOW_UNLIMITED_USES] = (
        result.get(
            CONF_CREATOR_ALLOW_UNLIMITED_USES,
            DEFAULT_CREATOR_ALLOW_UNLIMITED_USES,
        )
        is True
    )
    result[CONF_EXPOSE_LAST_USED_LABEL] = (
        result.get(CONF_EXPOSE_LAST_USED_LABEL, DEFAULT_EXPOSE_LAST_USED_LABEL) is True
    )
    result[CONF_NOTIFICATION_SERVICES] = normalize_notification_services(
        result.get(CONF_NOTIFICATION_SERVICES, [])
    )
    result[CONF_NOTIFICATION_EVENTS] = normalize_notification_events(
        result.get(CONF_NOTIFICATION_EVENTS, DEFAULT_NOTIFICATION_EVENTS)
    )
    result[CONF_GUEST_PORT] = int(result[CONF_GUEST_PORT])
    result[CONF_DEFAULT_DURATION_HOURS] = float(result[CONF_DEFAULT_DURATION_HOURS])
    result[CONF_DEFAULT_MAX_USES] = int(result[CONF_DEFAULT_MAX_USES])

    if not 0.1 <= result[CONF_CREATOR_MAX_DURATION_HOURS] <= 720:
        raise vol.Invalid("invalid_config")
    if not 1 <= result[CONF_CREATOR_MAX_USES] <= 1000:
        raise vol.Invalid("invalid_config")

    entity_domain, separator, object_id = result[CONF_ENTITY_ID].partition(".")
    if (
        not separator
        or not object_id
        or entity_domain != service_domain(result[CONF_SERVICE])
    ):
        raise vol.Invalid("domain_mismatch")
    if not result[CONF_ACCESS_NAME] or not result[CONF_ACTION_LABEL]:
        raise vol.Invalid("required")
    return result


def _set_flow_error(errors: dict[str, str], err: vol.Invalid) -> None:
    """Map validation reasons to the field shown by Home Assistant."""
    reason = str(err)
    if reason == "invalid_url":
        errors[CONF_PUBLIC_BASE_URL] = "invalid_url"
    elif reason == "invalid_notification_service":
        errors[CONF_NOTIFICATION_SERVICES] = "invalid_notification_service"
    elif reason == "invalid_notification_events":
        errors[CONF_NOTIFICATION_EVENTS] = "invalid_notification_events"
    elif reason == "invalid_arrival":
        errors["base"] = reason
    elif reason == "invalid_service":
        errors[CONF_SERVICE] = "invalid_service"
    elif reason == "domain_mismatch":
        errors[CONF_SERVICE] = "domain_mismatch"
    elif reason == "no_compatible_service":
        errors[CONF_ENTITY_ID] = "no_compatible_service"
    elif reason == "invalid_max_active_passes":
        errors[CONF_MAX_ACTIVE_PASSES] = reason
    elif reason == "invalid_creator_max_active_passes":
        errors[CONF_CREATOR_MAX_ACTIVE_PASSES] = reason
    else:
        errors["base"] = "invalid_config"


class _FeedbackFlowMixin:
    """Share the optional final hardware feedback step with options flows."""

    _is_options = False

    async def _async_configure_feedback(self, data: dict[str, Any]) -> ConfigFlowResult:
        self._pending_data = data
        return await self.async_step_feedback()

    async def async_step_feedback(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Validate all feedback settings together before saving an entry."""
        pending = getattr(self, "_pending_data", None)
        if not isinstance(pending, dict):
            first_step = (
                self.async_step_init if self._is_options else self.async_step_user
            )
            return await first_step()

        errors: dict[str, str] = {}
        current = getattr(self, "_feedback_current", {})
        if user_input is not None:
            current = user_input
            try:
                feedback = normalize_feedback_config(
                    {**user_input, CONF_ENTITY_ID: pending[CONF_ENTITY_ID]}
                )
                if pending.get("resident_user_ids"):
                    service = pending[CONF_SERVICE]
                    if (
                        not pending.get("arrival_zone")
                        or service
                        not in (
                            "cover.open_cover",
                            "button.press",
                            "input_button.press",
                        )
                        or feedback.get("feedback_goal") == "closed"
                        or (
                            service != "cover.open_cover"
                            and not (
                                feedback.get(CONF_MOVEMENT_ENTITY_ID)
                                and feedback.get(CONF_CLOSED_ENTITY_ID)
                            )
                        )
                    ):
                        raise vol.Invalid("invalid_arrival")
            except vol.Invalid as err:
                errors[str(err.path[0]) if err.path else "base"] = err.msg
            else:
                self._arrival_data = {**pending, **feedback, "arrival_guards": {}}
                return await self.async_step_arrival_cover()

        return self.async_show_form(
            step_id="feedback",
            data_schema=_feedback_schema(self.hass, current),
            errors=errors,
            last_step=not pending.get("arrival_covers"),
        )

    async def async_step_arrival_cover(self, user_input=None):
        """Collect a contact and any blocking inputs for each additional cover."""
        data = self._arrival_data
        guards = data["arrival_guards"]
        covers = data["arrival_covers"]
        errors = {}
        if user_input is not None:
            entity = covers[len(guards)]
            contact = user_input["closed_sensor"]
            if (
                not user_input["name"].strip()
                or contact in user_input.get("blockers", [])
                or contact == data.get(CONF_CLOSED_ENTITY_ID)
                or any(contact == other["closed_sensor"] for other in guards.values())
            ):
                errors["base"] = "invalid_arrival_cover"
            else:
                guards[entity] = {**user_input, "name": user_input["name"].strip()}
        if len(guards) == len(covers):
            return self.async_create_entry(
                title="" if self._is_options else data[CONF_ACCESS_NAME], data=data
            )
        entity = covers[len(guards)]
        previous = getattr(self, "_previous_guards", {}).get(entity, {})
        current = user_input if errors else previous
        return self.async_show_form(
            step_id="arrival_cover",
            description_placeholders={"cover": entity},
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "name", default=current.get("name", entity)
                    ): selector.TextSelector(),
                    vol.Required(
                        "closed_sensor",
                        description={"suggested_value": current.get("closed_sensor")},
                    ): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="binary_sensor")
                    ),
                    vol.Optional(
                        "blockers", default=current.get("blockers", [])
                    ): selector.EntitySelector(
                        selector.EntitySelectorConfig(
                            domain="binary_sensor", multiple=True
                        )
                    ),
                }
            ),
            errors=errors,
            last_step=len(guards) + 1 == len(covers),
        )


class GatePassConfigFlow(_FeedbackFlowMixin, config_entries.ConfigFlow, domain=DOMAIN):
    """Handle Gate Pass HA setup."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create one independently configurable access point."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                data, services = _prepare_action_input(self.hass, user_input)
            except vol.Invalid as err:
                _set_flow_error(errors, err)
            else:
                if len(services) > 1:
                    self._pending_data = data
                    self._action_services = services
                    self._action_default = services[0]
                    return await self.async_step_action()
                return await self._async_configure_feedback(data)

        users = await self.hass.auth.async_get_users()
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(self.hass, user_input, users=users),
            errors=errors,
            description_placeholders={"example_url": "https://gate.example.com"},
        )

    async def async_step_action(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose one of several safe actions for the selected entity domain."""
        pending = getattr(self, "_pending_data", None)
        services = getattr(self, "_action_services", [])
        if not isinstance(pending, dict) or not services:
            return await self.async_step_user()

        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                selected = normalize_service(user_input.get(CONF_SERVICE))
                if selected not in services:
                    raise vol.Invalid("invalid_service")
                data = _validate({**pending, CONF_SERVICE: selected})
            except vol.Invalid as err:
                _set_flow_error(errors, err)
            else:
                return await self._async_configure_feedback(data)

        entity_id = str(pending[CONF_ENTITY_ID])
        return self.async_show_form(
            step_id="action",
            data_schema=_action_schema(services, getattr(self, "_action_default", "")),
            errors=errors,
            description_placeholders={
                "entity_id": entity_id,
                "domain": entity_id.partition(".")[0],
            },
            last_step=False,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Return the options flow."""
        return GatePassOptionsFlow()


class GatePassOptionsFlow(_FeedbackFlowMixin, OptionsFlow):
    """Edit Gate Pass settings."""

    _is_options = True

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Update options and reload the integration."""
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        self._previous_guards = current.get("arrival_guards", {})
        self._feedback_current = {
            key: current[key] for key in FEEDBACK_KEYS if key in current
        }
        current_service = str(current.get(CONF_SERVICE, ""))
        if user_input is not None:
            try:
                options, services = _prepare_action_input(
                    self.hass, user_input, current_service=current_service
                )
            except vol.Invalid as err:
                _set_flow_error(errors, err)
            else:
                if len(services) > 1:
                    self._pending_data = options
                    self._action_services = services
                    self._action_default = (
                        current_service if current_service in services else services[0]
                    )
                    return await self.async_step_action()
                return await self._async_configure_feedback(options)
            current = user_input

        users = await self.hass.auth.async_get_users()
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(self.hass, current, users=users),
            errors=errors,
            description_placeholders={"example_url": "https://gate.example.com"},
        )

    async def async_step_action(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose one of several safe actions for the selected entity domain."""
        pending = getattr(self, "_pending_data", None)
        services = getattr(self, "_action_services", [])
        if not isinstance(pending, dict) or not services:
            return await self.async_step_init()

        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                selected = normalize_service(user_input.get(CONF_SERVICE))
                if selected not in services:
                    raise vol.Invalid("invalid_service")
                options = _validate({**pending, CONF_SERVICE: selected})
            except vol.Invalid as err:
                _set_flow_error(errors, err)
            else:
                return await self._async_configure_feedback(options)

        entity_id = str(pending[CONF_ENTITY_ID])
        return self.async_show_form(
            step_id="action",
            data_schema=_action_schema(services, getattr(self, "_action_default", "")),
            errors=errors,
            description_placeholders={
                "entity_id": entity_id,
                "domain": entity_id.partition(".")[0],
            },
            last_step=False,
        )
