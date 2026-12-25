"""Exercise capacity limits through the integration's registered HA services."""

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import voluptuous as vol

from custom_components.gate_pass.const import (
    CONF_ACCESS_NAME,
    CONF_ACTION_LABEL,
    CONF_CREATOR_MAX_ACTIVE_PASSES,
    CONF_ENTITY_ID,
    CONF_GUEST_PORT,
    CONF_LINK_CREATOR_USER_IDS,
    CONF_MAX_ACTIVE_PASSES,
    CONF_SERVICE,
    DATA_RUNTIMES,
    DOMAIN,
    EVENT_PASS_CREATED,
    SERVICE_CREATE_PASS,
    SERVICE_LIST_ACCESS_POINTS,
    SERVICE_LIST_ACTIVITY,
    SERVICE_LIST_PASSES,
)
from custom_components.gate_pass.pass_manager import PassManager

from .test_server_http import SnapshotStorage


class ValidationError(ValueError):
    """Keep the translated error fields exposed by Home Assistant."""

    def __init__(self, message=None, **kwargs):
        super().__init__(message)
        self.__dict__.update(kwargs)


class PermissionErrorWithContext(PermissionError):
    def __init__(self, **kwargs):
        super().__init__("Not authorized")
        self.__dict__.update(kwargs)


@pytest.fixture
def integration(monkeypatch):
    from custom_components.gate_pass import arrivals

    monkeypatch.setattr(arrivals, "Store", lambda *a: SnapshotStorage())

    def module(name, **attributes):
        value = ModuleType(name)
        value.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, value)
        return value

    module("homeassistant.components")
    module("homeassistant.components.http", StaticPathConfig=lambda *args: args)
    module("homeassistant.config_entries", ConfigEntry=object)
    module("homeassistant.const", EVENT_HOMEASSISTANT_STOP="stop")
    module(
        "homeassistant.core",
        HomeAssistant=object,
        ServiceCall=object,
        ServiceResponse=dict,
        SupportsResponse=SimpleNamespace(ONLY="only", OPTIONAL="optional"),
        callback=lambda function: function,
    )
    module(
        "homeassistant.exceptions",
        ConfigEntryNotReady=RuntimeError,
        ServiceValidationError=ValidationError,
        Unauthorized=PermissionErrorWithContext,
        UnknownUser=PermissionErrorWithContext,
    )
    cv = module(
        "homeassistant.helpers.config_validation",
        config_entry_only_config_schema=lambda domain: {},
        string=str,
        datetime=vol.Coerce(
            lambda value: (
                value if isinstance(value, datetime) else datetime.fromisoformat(value)
            )
        ),
    )
    monkeypatch.setattr(
        sys.modules["homeassistant.helpers"], "config_validation", cv, raising=False
    )
    module("homeassistant.helpers.typing", ConfigType=dict)
    name = "custom_components.gate_pass._creation_service_test"
    path = Path(__file__).parents[1] / "custom_components/gate_pass/__init__.py"
    spec = importlib.util.spec_from_loader(
        name, SourceFileLoader(name, str(path)), is_package=False
    )
    loaded = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, loaded)
    spec.loader.exec_module(loaded)
    return loaded


class ServiceRegistry:
    """Run registered handlers with their real input schemas and trusted context."""

    def __init__(self):
        self.registered = {}

    def has_service(self, domain, service):
        return (domain, service) in self.registered

    def async_register(self, domain, service, handler, *, schema, supports_response):
        self.registered[domain, service] = (handler, schema, supports_response)

    async def call(self, service, *, user="creator-a", data=None):
        handler, schema, _response = self.registered[DOMAIN, service]
        return await handler(
            SimpleNamespace(
                data=schema(data or {}),
                context=SimpleNamespace(user_id=user),
                return_response=True,
            )
        )


@pytest.fixture
async def app(integration, monkeypatch):
    registry = ServiceRegistry()
    users = {
        "creator-a": SimpleNamespace(is_admin=False),
        "creator-b": SimpleNamespace(is_admin=False),
        "admin": SimpleNamespace(is_admin=True),
        "outsider": SimpleNamespace(is_admin=False),
    }
    hass = SimpleNamespace(
        data={},
        services=registry,
        http=SimpleNamespace(async_register_static_paths=AsyncMock()),
        auth=SimpleNamespace(async_get_user=AsyncMock(side_effect=users.get)),
        bus=SimpleNamespace(async_fire=Mock(), async_listen_once=Mock()),
        config_entries=SimpleNamespace(
            async_entries=Mock(return_value=[]),
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(return_value=True),
        ),
    )
    notify = AsyncMock()
    monkeypatch.setattr(integration, "async_send_notification", notify)
    assert await integration.async_setup(hass, {})

    async def add_access_point(*, global_limit=100, creator_limit=20, entry_id="one"):
        config = {
            CONF_ACCESS_NAME: "Garage",
            CONF_ACTION_LABEL: "Open",
            CONF_ENTITY_ID: "button.garage",
            CONF_SERVICE: "button.press",
            CONF_GUEST_PORT: 8922,
            CONF_LINK_CREATOR_USER_IDS: ["creator-a", "creator-b"],
            CONF_MAX_ACTIVE_PASSES: global_limit,
            CONF_CREATOR_MAX_ACTIVE_PASSES: creator_limit,
        }
        storage = SnapshotStorage()
        manager = PassManager(storage, max_active_passes=global_limit)
        await manager.async_load()
        server = SimpleNamespace(
            build_guest_url=Mock(return_value="https://gate.test/guest")
        )
        runtime = integration.GatePassRuntime(entry_id, config, manager, server)
        hass.data[DOMAIN][DATA_RUNTIMES][entry_id] = runtime
        return SimpleNamespace(
            runtime=runtime, manager=manager, storage=storage, server=server
        )

    return SimpleNamespace(
        hass=hass, services=registry, notify=notify, add_access_point=add_access_point
    )


def assert_no_creation_side_effects(app, access):
    app.hass.bus.async_fire.assert_not_called()
    app.notify.assert_not_awaited()
    access.server.build_guest_url.assert_not_called()


def reset_creation_side_effects(app, access):
    app.hass.bus.async_fire.reset_mock()
    app.notify.reset_mock()
    access.server.build_guest_url.reset_mock()


async def test_creator_quota_includes_scheduled_links_but_not_another_creators(app):
    access = await app.add_access_point(global_limit=5, creator_limit=2)
    first = await app.services.call(SERVICE_CREATE_PASS, data={"label": "A now"})
    scheduled = await app.services.call(
        SERVICE_CREATE_PASS,
        data={
            "label": "A later",
            "valid_from": datetime.now(timezone.utc) + timedelta(days=1),
        },
    )
    assert first["guest_url"] and scheduled["guest_url"]
    assert app.hass.bus.async_fire.call_args.args[0] == EVENT_PASS_CREATED
    snapshot = access.storage.data
    reset_creation_side_effects(app, access)

    with pytest.raises(ValidationError) as failure:
        await app.services.call(SERVICE_CREATE_PASS, data={"label": "A rejected"})

    assert failure.value.translation_domain == DOMAIN
    assert failure.value.translation_key == "creator_limit"
    assert failure.value.translation_placeholders == {"limit": "2"}
    assert_no_creation_side_effects(app, access)
    assert access.storage.data == snapshot

    second_creator = await app.services.call(
        SERVICE_CREATE_PASS, user="creator-b", data={"label": "B allowed"}
    )
    own = await app.services.call(SERVICE_LIST_PASSES)
    other = await app.services.call(SERVICE_LIST_PASSES, user="creator-b")
    assert {item["pass_id"] for item in own["passes"]} == {
        first["pass_id"],
        scheduled["pass_id"],
    }
    assert [item["pass_id"] for item in other["passes"]] == [second_creator["pass_id"]]
    activity = await app.services.call(SERVICE_LIST_ACTIVITY)
    assert {item["label"] for item in activity["activity"]} == {"A now", "A later"}
    assert own["permissions"] == {
        "can_create": True,
        "can_manage": False,
        "can_revoke": True,
    }
    assert own["creation_limits"]["max_active_passes"] == 2
    assert own["creation_limits"]["restricted"] is True


@pytest.mark.parametrize("user", ["admin", None])
async def test_admin_and_internal_calls_obey_global_capacity_without_creator_quota(
    app, monkeypatch, user
):
    access = await app.add_access_point(global_limit=3, creator_limit=1)
    create = AsyncMock(wraps=access.manager.async_create)
    monkeypatch.setattr(access.manager, "async_create", create)
    for index in range(3):
        result = await app.services.call(
            SERVICE_CREATE_PASS, user=user, data={"label": str(index)}
        )
        assert result["guest_url"]
        assert create.call_args.kwargs.get("creator_max_active_passes") is None
        assert create.call_args.kwargs["created_by_user_id"] == user
    reset_creation_side_effects(app, access)

    with pytest.raises(ValidationError) as failure:
        await app.services.call(SERVICE_CREATE_PASS, user=user)

    assert failure.value.translation_key == "access_point_limit"
    assert failure.value.translation_domain == DOMAIN
    assert failure.value.translation_placeholders == {"limit": "3"}
    assert_no_creation_side_effects(app, access)
    assert len(await access.manager.async_list_active()) == 3


@pytest.mark.parametrize(
    "field,value",
    [
        ("created_by_user_id", "creator-b"),
        ("creator_max_active_passes", 1000),
        ("max_active_passes", 1000),
    ],
)
async def test_service_schema_rejects_owner_or_quota_overrides(app, field, value):
    access = await app.add_access_point()

    with pytest.raises(vol.Invalid):
        await app.services.call(SERVICE_CREATE_PASS, data={field: value})

    assert_no_creation_side_effects(app, access)
    assert not await access.manager.async_list_active()


async def test_creator_identity_and_quota_come_from_context_and_runtime(
    app, monkeypatch
):
    access = await app.add_access_point(global_limit=5, creator_limit=2)
    create = AsyncMock(wraps=access.manager.async_create)
    monkeypatch.setattr(access.manager, "async_create", create)
    await app.services.call(SERVICE_CREATE_PASS, user="creator-b")
    assert create.call_args.kwargs["created_by_user_id"] == "creator-b"
    assert create.call_args.kwargs["creator_max_active_passes"] == 2
    assert access.storage.data["passes"][0]["created_by_user_id"] == "creator-b"


@pytest.mark.parametrize(
    "user,expected_limit,manage",
    [
        ("creator-a", 20, False),
        ("admin", 100, True),
        (None, 100, True),
    ],
)
async def test_access_point_metadata_exposes_callers_capacity_and_permissions(
    app, user, expected_limit, manage
):
    await app.add_access_point()

    result = await app.services.call(SERVICE_LIST_ACCESS_POINTS, user=user)

    point = result["access_points"][0]
    assert point["creation_limits"]["max_active_passes"] == expected_limit
    assert point["creation_limits"]["restricted"] is not manage
    assert point["permissions"] == {
        "can_create": True,
        "can_manage": manage,
        "can_revoke": True,
    }


async def test_unauthorized_user_cannot_create_or_discover_capacity(app):
    access = await app.add_access_point()
    assert await app.services.call(SERVICE_LIST_ACCESS_POINTS, user="outsider") == {
        "access_points": []
    }
    with pytest.raises(PermissionErrorWithContext):
        await app.services.call(SERVICE_CREATE_PASS, user="outsider")
    assert_no_creation_side_effects(app, access)


@pytest.mark.parametrize(
    "data_limit,options_limit,expected",
    [
        (None, None, 100),
        (4, None, 4),
        (4, 2, 2),
    ],
)
async def test_actual_entry_setup_passes_merged_capacity_to_manager(
    app, integration, monkeypatch, data_limit, options_limit, expected
):
    config = {
        CONF_ACCESS_NAME: "Garage",
        CONF_ENTITY_ID: "button.garage",
        CONF_SERVICE: "button.press",
        CONF_GUEST_PORT: 8922,
    }
    if data_limit is not None:
        config[CONF_MAX_ACTIVE_PASSES] = data_limit
    options = {} if options_limit is None else {CONF_MAX_ACTIVE_PASSES: options_limit}
    entry = SimpleNamespace(
        entry_id="one",
        title="Garage",
        data=config,
        options=options,
        async_on_unload=Mock(),
        add_update_listener=Mock(),
    )
    app.hass.config_entries.async_entries.return_value = [entry]
    monkeypatch.setattr(
        integration,
        "HomeAssistantPassStorage",
        lambda *args, **kwargs: SnapshotStorage(),
    )
    constructor = Mock(wraps=PassManager)
    monkeypatch.setattr(integration, "PassManager", constructor)
    monkeypatch.setattr(integration.GuestServer, "async_start", AsyncMock())

    assert await integration.async_setup_entry(app.hass, entry)

    assert constructor.call_args.kwargs["max_active_passes"] == expected
    assert await integration.async_unload_entry(app.hass, entry)


async def test_resident_service_is_scoped_to_caller(app, monkeypatch):
    from custom_components.gate_pass import arrivals

    access = await app.add_access_point()
    app.hass.auth.async_get_user = AsyncMock(
        return_value=SimpleNamespace(is_active=True, system_generated=False)
    )
    access.runtime.config.update(
        resident_user_ids=["creator-a"], arrival_zone="zone.home"
    )
    access.runtime.arrivals = arrivals.Arrivals(app.hass, access.runtime)
    monkeypatch.setattr(arrivals, "phones", lambda h, u: {})
    data = {
        "config_entry_id": "one",
        "phone": "",
        "enabled": False,
        "android_auto": False,
        "notify": False,
        "start": "00:00",
        "end": "00:00",
        "cooldown": 10,
    }
    call = app.services.call
    assert (await call("resident_settings", user="outsider"))["points"] == []
    with pytest.raises(PermissionError):
        await call("resident_settings", user=None)
    with pytest.raises(PermissionError):
        await call("resident_settings", user="creator-b", data=data)
    for extra in [
        {"user_id": "creator-b"},
        {"cooldown": 0},
        {"start": "24:00"},
        {"entity_id": "button.other"},
    ]:
        with pytest.raises(vol.Invalid):
            await call("resident_settings", data={**data, **extra})
    response = await call("resident_settings", data=data)
    assert response["points"][0]["rule"]["enabled"] is False
    assert (await call("resident_settings")) == response
