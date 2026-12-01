"""Constants for Gate Pass HA."""

from typing import Final

DOMAIN: Final = "gate_pass"

CONF_ACCESS_NAME: Final = "access_name"
CONF_ACTION_LABEL: Final = "action_label"
CONF_ENTITY_ID: Final = "entity_id"
CONF_SERVICE: Final = "service"
CONF_GUEST_PORT: Final = "guest_port"
CONF_PUBLIC_BASE_URL: Final = "public_base_url"
CONF_LINK_CREATOR_USER_IDS: Final = "link_creator_user_ids"
CONF_MAX_ACTIVE_PASSES: Final = "max_active_passes"
CONF_CREATOR_MAX_ACTIVE_PASSES: Final = "creator_max_active_passes"
CONF_CREATOR_MAX_DURATION_HOURS: Final = "creator_max_duration_hours"
CONF_CREATOR_MAX_USES: Final = "creator_max_uses"
CONF_CREATOR_ALLOW_UNLIMITED_USES: Final = "creator_allow_unlimited_uses"
CONF_EXPOSE_LAST_USED_LABEL: Final = "expose_last_used_label"
# Kept as a read-only fallback for configurations created before 0.4.0-beta.2.
CONF_NOTIFICATION_SERVICE: Final = "notification_service"
CONF_NOTIFICATION_SERVICES: Final = "notification_services"
CONF_NOTIFICATION_EVENTS: Final = "notification_events"
CONF_DEFAULT_DURATION_HOURS: Final = "default_duration_hours"
CONF_DEFAULT_MAX_USES: Final = "default_max_uses"
CONF_MOVEMENT_ENTITY_ID: Final = "movement_entity_id"
CONF_MOVEMENT_ACTIVE_STATE: Final = "movement_active_state"
CONF_OPEN_ENTITY_ID: Final = "open_entity_id"
CONF_OPEN_ACTIVE_STATE: Final = "open_active_state"
CONF_CLOSED_ENTITY_ID: Final = "closed_entity_id"
CONF_CLOSED_ACTIVE_STATE: Final = "closed_active_state"
CONF_FEEDBACK_GOAL: Final = "feedback_goal"
CONF_MOVEMENT_TIMEOUT: Final = "movement_timeout"
CONF_TRAVEL_TIMEOUT: Final = "travel_timeout"

DEFAULT_ACCESS_NAME: Final = "Garage gate"
DEFAULT_ACTION_LABEL: Final = "Open gate"
DEFAULT_SERVICE: Final = "button.press"
DEFAULT_GUEST_PORT: Final = 8922
DEFAULT_DURATION_HOURS: Final = 1.0
DEFAULT_MAX_USES: Final = 1
MAX_DURATION_HOURS: Final = 720.0
MAX_USES: Final = 1000
MAX_ACTIVE_PASSES: Final = 10000
DEFAULT_MAX_ACTIVE_PASSES: Final = 100
DEFAULT_CREATOR_MAX_ACTIVE_PASSES: Final = 20
DEFAULT_CREATOR_MAX_DURATION_HOURS: Final = MAX_DURATION_HOURS
DEFAULT_CREATOR_MAX_USES: Final = MAX_USES
DEFAULT_CREATOR_ALLOW_UNLIMITED_USES: Final = True
DEFAULT_EXPOSE_LAST_USED_LABEL: Final = False
DEFAULT_NOTIFICATION_EVENTS: Final = ["used"]
NOTIFICATION_EVENTS: Final = ("created", "used", "revoked")
DEFAULT_MOVEMENT_ACTIVE_STATE: Final = "on"
DEFAULT_OPEN_ACTIVE_STATE: Final = "on"
DEFAULT_CLOSED_ACTIVE_STATE: Final = "on"
DEFAULT_FEEDBACK_GOAL: Final = "movement"
DEFAULT_MOVEMENT_TIMEOUT: Final = 10.0
DEFAULT_TRAVEL_TIMEOUT: Final = 60.0

SERVICE_CREATE_PASS: Final = "create_pass"
SERVICE_LIST_ACCESS_POINTS: Final = "list_access_points"
SERVICE_LIST_PASSES: Final = "list_passes"
SERVICE_LIST_ACTIVITY: Final = "list_activity"
SERVICE_EXPORT_ACTIVITY: Final = "export_activity"
SERVICE_CLEAR_ACTIVITY: Final = "clear_activity"
SERVICE_REVOKE_PASS: Final = "revoke_pass"
SERVICE_REVOKE_ALL: Final = "revoke_all"

ATTR_LABEL: Final = "label"
ATTR_DURATION_HOURS: Final = "duration_hours"
ATTR_MAX_USES: Final = "max_uses"
ATTR_VALID_FROM: Final = "valid_from"
ATTR_PASS_ID: Final = "pass_id"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"

EVENT_PASS_CREATED: Final = "gate_pass_created"
EVENT_PASS_REVOKED: Final = "gate_pass_revoked"
EVENT_PASS_USED: Final = "gate_pass_used"
EVENT_PASS_ATTEMPTED: Final = "gate_pass_attempted"
EVENT_ACTIVITY_CLEARED: Final = "gate_pass_activity_cleared"

CARD_URL: Final = "/gate-pass/gate-pass-card.js"
STORAGE_KEY: Final = f"{DOMAIN}.passes"
STORAGE_MIGRATION_KEY: Final = f"{DOMAIN}.storage_migration"
STORAGE_VERSION: Final = 1
ACTIVITY_LIMIT: Final = 200
TERMINAL_PASS_LIMIT: Final = 200
PLATFORMS: Final = ("sensor",)

DATA_RUNTIMES: Final = "runtimes"
DATA_SERVERS: Final = "servers"
DATA_SERVER_LOCKS: Final = "server_locks"
