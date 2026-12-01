"""Tests for independent multi-device notifications."""

import asyncio
from types import SimpleNamespace

import pytest

from custom_components.gate_pass.const import (
    CONF_ACCESS_NAME,
    CONF_NOTIFICATION_EVENTS,
    CONF_NOTIFICATION_SERVICE,
    CONF_NOTIFICATION_SERVICES,
)
from custom_components.gate_pass.notifications import async_send_notification


class FakeServices:
    """Record notify calls and optionally fail selected services."""

    def __init__(self, *, fail: set[str] | None = None) -> None:
        self.calls: list[str] = []
        self.messages: list[str] = []
        self.fail = fail or set()

    def has_service(self, domain: str, service: str) -> bool:
        return domain == "notify" and service != "missing"

    async def async_call(
        self,
        domain: str,
        service: str,
        _data: dict[str, str],
        *,
        blocking: bool,
    ) -> None:
        assert domain == "notify"
        assert blocking
        self.calls.append(service)
        self.messages.append(_data["message"])
        if service in self.fail:
            raise RuntimeError("notification failed")


async def test_notification_is_sent_to_every_selected_device() -> None:
    services = FakeServices()
    hass = SimpleNamespace(services=services, config=SimpleNamespace(language="de"))
    config = {
        CONF_ACCESS_NAME: "Garage",
        CONF_NOTIFICATION_SERVICES: [
            "notify.mobile_app_one",
            "notify.mobile_app_two",
        ],
        CONF_NOTIFICATION_EVENTS: ["used"],
    }

    await async_send_notification(hass, config, "used", label="Gast")

    assert services.calls == ["mobile_app_one", "mobile_app_two"]


async def test_failed_device_does_not_block_remaining_devices() -> None:
    services = FakeServices(fail={"mobile_app_one"})
    hass = SimpleNamespace(services=services, config=SimpleNamespace(language="en"))
    config = {
        CONF_ACCESS_NAME: "Garage",
        CONF_NOTIFICATION_SERVICES: [
            "notify.mobile_app_one",
            "notify.mobile_app_two",
        ],
        CONF_NOTIFICATION_EVENTS: ["created"],
    }

    await async_send_notification(hass, config, "created", label="Guest")

    assert services.calls == ["mobile_app_one", "mobile_app_two"]


async def test_legacy_single_notification_service_still_works() -> None:
    services = FakeServices()
    hass = SimpleNamespace(services=services, config=SimpleNamespace(language="en"))
    config = {
        CONF_ACCESS_NAME: "Garage",
        CONF_NOTIFICATION_SERVICE: "notify.mobile_app_legacy",
        CONF_NOTIFICATION_EVENTS: ["revoked"],
    }

    await async_send_notification(hass, config, "revoked", label="Guest")

    assert services.calls == ["mobile_app_legacy"]


async def test_multiple_notifications_run_concurrently() -> None:
    both_started = asyncio.Event()

    class ConcurrentServices(FakeServices):
        async def async_call(
            self,
            domain: str,
            service: str,
            _data: dict[str, str],
            *,
            blocking: bool,
        ) -> None:
            assert domain == "notify"
            assert blocking
            self.calls.append(service)
            if len(self.calls) == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), timeout=0.5)

    services = ConcurrentServices()
    hass = SimpleNamespace(services=services, config=SimpleNamespace(language="en"))
    config = {
        CONF_ACCESS_NAME: "Garage",
        CONF_NOTIFICATION_SERVICES: ["notify.one", "notify.two"],
        CONF_NOTIFICATION_EVENTS: ["used"],
    }

    await asyncio.wait_for(
        async_send_notification(hass, config, "used", label="Guest"), timeout=1
    )

    assert services.calls == ["one", "two"]


@pytest.mark.parametrize("language", ["de", "en"])
@pytest.mark.parametrize(
    "outcome",
    [
        None,
        "command_sent",
        "movement_unconfirmed",
        "target_unconfirmed",
        "feedback_unavailable",
        "feedback_inconsistent",
        "action_failed",
        "service_timeout",
        "cancelled",
    ],
)
async def test_unconfirmed_notification_never_claims_success(language, outcome):
    services = FakeServices()
    hass = SimpleNamespace(services=services, config=SimpleNamespace(language=language))
    config = {
        CONF_ACCESS_NAME: "Garage",
        CONF_NOTIFICATION_SERVICES: ["notify.phone"],
        CONF_NOTIFICATION_EVENTS: ["used"],
    }

    await async_send_notification(hass, config, "used", label="Guest", outcome=outcome)

    message = services.messages[0]
    assert "erfolgreich" not in message
    assert "success" not in message
    assert "fully open" not in message
    assert "fully closed" not in message
    assert "vollständig" not in message
    assert "Torbewegung bestätigt." not in message.replace(
        "Keine Torbewegung bestätigt.", ""
    )
    assert "Gate movement confirmed." not in message
    if outcome is None or outcome == "command_sent":
        assert ("nicht überprüft" if language == "de" else "not checked") in message
    elif outcome == "action_failed":
        assert (
            "meldete einen Fehler" if language == "de" else "reported an error"
        ) in message
    elif outcome == "service_timeout":
        assert (
            "nicht rechtzeitig geantwortet" if language == "de" else "timed out"
        ) in message


@pytest.mark.parametrize("language", ["de", "en"])
@pytest.mark.parametrize(
    "outcome",
    [
        "target_unconfirmed",
        "feedback_unavailable",
        "feedback_inconsistent",
        "action_failed",
        "service_timeout",
        "cancelled",
    ],
)
async def test_partial_notification_preserves_confirmed_movement(language, outcome):
    services = FakeServices()
    hass = SimpleNamespace(services=services, config=SimpleNamespace(language=language))
    config = {CONF_ACCESS_NAME: "Garage", CONF_NOTIFICATION_SERVICES: ["notify.phone"]}

    await async_send_notification(
        hass, config, "used", label="Guest", outcome=outcome, confirmed=True
    )

    message = services.messages[0]
    assert (
        "Torbewegung bestätigt." if language == "de" else "Gate movement confirmed."
    ) in message
    assert (
        "Bitte Tor prüfen." if language == "de" else "Please check the gate."
    ) in message
    assert "success" not in message
    assert "erfolgreich" not in message


@pytest.mark.parametrize(
    "language,outcome,expected",
    [
        ("de", "motion_confirmed", '"Guest": Torbewegung bestätigt.'),
        ("en", "motion_confirmed", '"Guest": Gate movement confirmed.'),
        ("de", "opened", '"Guest": Tor vollständig geöffnet.'),
        ("en", "opened", '"Guest": Gate fully open.'),
        ("de", "closed", '"Guest": Tor vollständig geschlossen.'),
        ("en", "closed", '"Guest": Gate fully closed.'),
    ],
)
async def test_confirmed_notifications_describe_only_observed_result(
    language, outcome, expected
):
    services = FakeServices()
    hass = SimpleNamespace(services=services, config=SimpleNamespace(language=language))
    config = {CONF_ACCESS_NAME: "Garage", CONF_NOTIFICATION_SERVICES: ["notify.phone"]}

    await async_send_notification(
        hass, config, "used", label="Guest", outcome=outcome, confirmed=True
    )

    assert services.messages == [expected]
