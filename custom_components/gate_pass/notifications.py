"""Optional administrator-configured Gate Pass notifications."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.core import HomeAssistant

from .const import (
    CONF_ACCESS_NAME,
    CONF_NOTIFICATION_EVENTS,
    CONF_NOTIFICATION_SERVICE,
    CONF_NOTIFICATION_SERVICES,
    DEFAULT_NOTIFICATION_EVENTS,
)

_LOGGER = logging.getLogger(__name__)


def _use_message(label: str, outcome: str | None, confirmed: bool, german: bool) -> str:
    """Describe the observed result without turning a command into a success."""
    if outcome is None or outcome == "command_sent":
        detail = (
            "Befehl gesendet. Torbewegung wurde nicht überprüft."
            if german
            else "Command sent. Gate movement was not checked."
        )
    elif confirmed and outcome in ("motion_confirmed", "opened", "closed"):
        details = {
            "motion_confirmed": ("Torbewegung bestätigt.", "Gate movement confirmed."),
            "opened": ("Tor vollständig geöffnet.", "Gate fully open."),
            "closed": ("Tor vollständig geschlossen.", "Gate fully closed."),
        }
        detail = details[outcome][0 if german else 1]
    else:
        details = {
            "target_unconfirmed": (
                "Zielendlage nicht bestätigt.",
                "Target position not confirmed.",
            ),
            "movement_unconfirmed": (
                "Keine Torbewegung bestätigt.",
                "No gate movement confirmed.",
            ),
            "feedback_unavailable": (
                "Rückmeldung nicht verfügbar; Fahrtabschluss unbestätigt.",
                "Feedback unavailable; completion not confirmed.",
            ),
            "feedback_inconsistent": (
                "Rückmeldung widersprüchlich; Fahrtabschluss unbestätigt.",
                "Feedback inconsistent; completion not confirmed.",
            ),
            "action_failed": (
                "Home-Assistant-Aktion meldete einen Fehler; Fahrtabschluss unbestätigt.",
                "Home Assistant action reported an error; completion not confirmed.",
            ),
            "service_timeout": (
                "Home-Assistant-Aktion hat nicht rechtzeitig geantwortet; Fahrtabschluss unbestätigt.",
                "Home Assistant action timed out; completion not confirmed.",
            ),
            "cancelled": (
                "Prüfung abgebrochen; Fahrtabschluss unbestätigt.",
                "Verification cancelled; completion not confirmed.",
            ),
        }
        detail = details.get(
            outcome, ("Torreaktion unbestätigt.", "Gate response not confirmed.")
        )[0 if german else 1]
        if confirmed:
            detail = (
                "Torbewegung bestätigt. " if german else "Gate movement confirmed. "
            ) + detail
        detail += " Bitte Tor prüfen." if german else " Please check the gate."
    return f'"{label}": {detail}'


async def async_send_notification(
    hass: HomeAssistant,
    config: dict[str, Any],
    event_type: str,
    *,
    label: str = "",
    count: int | None = None,
    outcome: str | None = None,
    confirmed: bool = False,
) -> None:
    """Send one configured lifecycle notification without affecting pass actions."""
    enabled_events = config.get(CONF_NOTIFICATION_EVENTS, DEFAULT_NOTIFICATION_EVENTS)
    notification_services = config.get(CONF_NOTIFICATION_SERVICES)
    if notification_services is None:
        legacy_service = str(config.get(CONF_NOTIFICATION_SERVICE, "")).strip()
        notification_services = [legacy_service] if legacy_service else []
    elif isinstance(notification_services, str):
        notification_services = [notification_services]
    elif not isinstance(notification_services, (list, tuple, set)):
        notification_services = []
    if not notification_services or event_type not in enabled_events:
        return

    access_name = str(config[CONF_ACCESS_NAME])
    german = str(getattr(hass.config, "language", "en")).lower().startswith("de")
    if event_type == "created":
        message = (
            f'Zugang "{label}" wurde erstellt.'
            if german
            else f'Pass "{label}" was created.'
        )
    elif event_type == "revoked" and count is not None:
        message = (
            f"{count} Zugang/Zugänge wurden widerrufen."
            if german
            else f"{count} pass(es) were revoked."
        )
    elif event_type == "revoked":
        message = (
            f'Zugang "{label}" wurde widerrufen.'
            if german
            else f'Pass "{label}" was revoked.'
        )
    else:
        message = _use_message(label, outcome, confirmed, german)

    async def _async_send_one(notification_service: str) -> None:
        domain, _, service = str(notification_service).partition(".")
        if not hass.services.has_service(domain, service):
            _LOGGER.warning(
                "Gate Pass notification service %s is unavailable",
                notification_service,
            )
            return
        try:
            await hass.services.async_call(
                domain,
                service,
                {"title": f"Gate Pass: {access_name}", "message": message},
                blocking=True,
            )
        except Exception:
            _LOGGER.exception(
                "Gate Pass %s notification failed for %s",
                event_type,
                notification_service,
            )

    await asyncio.gather(
        *(
            _async_send_one(str(notification_service))
            for notification_service in dict.fromkeys(notification_services)
        )
    )
