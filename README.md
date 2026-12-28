<p align="center">
  <img src="custom_components/gate_pass/brand/icon@2x.png" width="144" alt="Gate Pass HA logo">
</p>

# Gate Pass HA

[![Release](https://img.shields.io/github/v/release/JayTheG5368/gate-pass-ha?display_name=tag&sort=semver)](https://github.com/JayTheG5368/gate-pass-ha/releases)
[![CI](https://github.com/JayTheG5368/gate-pass-ha/actions/workflows/ci.yml/badge.svg)](https://github.com/JayTheG5368/gate-pass-ha/actions/workflows/ci.yml)
[![HACS](https://github.com/JayTheG5368/gate-pass-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/JayTheG5368/gate-pass-ha/actions/workflows/validate.yml)
[![License](https://img.shields.io/github/license/JayTheG5368/gate-pass-ha)](LICENSE)

Gate Pass HA creates temporary public links for preconfigured Home Assistant
actions. It is designed for gates, garage doors, entry doors, and similar access
points without exposing general Home Assistant controls to guests.

> [!IMPORTANT]
> Gate Pass HA is beta software that can control physical access. Test every
> update locally before relying on it and read the [security guidance](SECURITY.md).

## Features

- One fixed server-side Home Assistant action per access point
- Automatic action detection from the selected entity domain
- Optional hardware feedback from separate movement, open, and closed sensors
- Separate confirmation of movement and the requested end position
- Optional multiple access points with a shared or separate public URL and port
- Temporary guest links with expiry and optional use limits
- Immediate or scheduled activation
- Configurable limits on active and scheduled links per access point and creator
- QR code and link generation in a Lovelace card
- Mobile-friendly validity and use selectors
- Individual and bulk revocation with confirmation
- Persistent activity history for creation, command attempts, confirmed results, and revocation
- Optional notifications with the actual outcome of each access attempt
- Home Assistant sensors for active passes and the last physically confirmed successful use
- Privacy-conscious CSV activity export
- Automatic guest-page light/dark theme with a manual toggle
- Separate guest web server for Cloudflare Tunnel and reverse proxies
- Admin-only pass creation, listing, and revocation
- Secret hashes only in Home Assistant storage
- Pre-dispatch rejections do not consume a use; ambiguous dispatched attempts do
- Restrictive browser security headers, origin checks, and no access log

## Installation

### HACS custom repository

Until Gate Pass HA is included in the default HACS catalog, add it as a custom
repository:

1. Open **HACS** in Home Assistant.
2. Open the three-dot menu and select **Custom repositories**.
3. Add `https://github.com/JayTheG5368/gate-pass-ha`.
4. Select **Integration** as the category.
5. Download **Gate Pass HA** and restart Home Assistant.

### Manual installation

Copy `custom_components/gate_pass` from the latest release to:

```text
/config/custom_components/gate_pass
```

Restart Home Assistant completely.

## Configuration

Open **Settings -> Devices & services -> Add integration**, search for
**Gate Pass HA**, and configure the first guest action. Add the integration again
for every additional access point.

| Field | Example | Description |
|---|---|---|
| Access point name | `Garage gate` | Name shown to administrators and guests |
| Guest action label | `Open gate` | Text on the public action button |
| Target entity | `button.garage_gate_open` | Entity controlled by the guest link |
| Guest action | `button.press` | Detected automatically; shown as a choice only when several safe actions match |
| Local guest port | `8922` | Port used only by the guest web server |
| Public base URL | `https://gate.example.com` | Public HTTPS origin, without a path |
| Maximum active and scheduled links for this access point | `100` | Total link limit, including administrators and automations; whole numbers from 1 to 10000 |
| Allowed link creators | `Family member` | Optional non-admin users who may manage their own links |
| Maximum active and scheduled links per creator | `20` | Additional limit for each selected non-admin creator; whole numbers from 1 to 10000 |
| Creator maximum validity | `24` | Optional maximum hours for non-admin link creators |
| Creator maximum use limit | `5` | Optional maximum finite uses for non-admin link creators |
| Allow creator unlimited use | `Off` | Whether non-admin creators may select unlimited uses |
| Expose last-used link name | `Off` | Optional sensor attribute visible to users with sensor access |
| Notification devices | `Phone, Tablet` | Optional multi-select of registered `notify.*` services |
| Notification events | `Access attempt` | Optional selection of creation, access attempts, and revocation events |
| Default validity | `1` | Default validity in hours |
| Default use limit | `1` | `0` means unlimited until expiry |

Gate Pass detects the entity domain and only offers actions that can be called
with that entity alone. A `button.*` entity automatically uses `button.press`.
Domains with several useful actions, such as `switch.*`, `cover.*`, or `lock.*`,
show a second selection step. Existing advanced manual actions remain available
when editing an access point.

The public base URL is optional. When it is empty, Gate Pass uses an automatic
local URL. When it is configured, generated links use that URL exactly and do
not append the local guest port.

Allowed link creators are configured separately for every access point. The
field is empty by default, preserving administrator-only access. A selected
non-admin user can create, list, and revoke only links created by that same Home
Assistant user. Administrators can still manage every link and the complete
activity history. Existing links without owner information remain
administrator-only.

The creator validity and per-link use limits apply only to selected
non-administrator link creators. Administrators and trusted internal Home
Assistant automations are exempt from those personal limits. New links from
every creator remain subject to the access-point link limit described below.

Notification devices are optional. The multi-select lists the currently
registered device-specific `notify.*` services and still accepts a manual
service name as a fallback. The same message is sent independently to every
selected device. You can independently select notifications for
creation, access attempts, and revocation. Attempt messages distinguish command
delivery, confirmed movement, confirmed end positions, and incomplete results.
Notification failures never undo or
consume an additional access action, and one unavailable device does not block
the remaining devices.

### Active and scheduled link limits

Each access point allows **100 active and scheduled links** by default. Each
selected non-administrator link creator additionally has a default limit of
**20 own links** at that access point. Configure both limits in setup or options
using whole numbers from **1 to 10000**. The access-point total applies to links
created by administrators and trusted internal automations as well. They are
exempt from the personal link-count limit.

A link counts while it is active, unexpired, and has remaining uses. Scheduled
links count before their activation time. Expired, revoked, and exhausted links
do not count. These creation limits are separate from the number of times an
individual link may be used and from the retention of terminal pass records.

Lowering a limit preserves all existing links, even when their count already
exceeds the new setting. Only new creation is refused until the count is below
every applicable limit. Revoke own links that are no longer needed or wait for
them to expire. If the access-point total is full because of other creators'
links, contact an administrator.

The checks run server-side together with creation under the same lock, so
parallel Home Assistant service calls cannot exceed the configured limits.
The Lovelace card shows the applicable limits and a localized error when a new
link cannot be created. Direct service calls enforce the same limits.

### Optional gate feedback

Setup and options include a final **Confirm the gate response (optional)** step
(German: **Torrückmeldung prüfen (optional)**). Existing installations retain
their configured action and links. Without feedback, the guest page reports
**Command sent – movement not checked**; it does not claim that the gate moved.

Select the actual hardware-backed `binary_sensor` entities. A separate motion
sensor and two end contacts can be selected directly; no combined template cover
is required. The following entity IDs are examples, not installation defaults:

| Field | Example | Meaning |
|---|---|---|
| Movement sensor | `binary_sensor.gate_moving` | Required when feedback is enabled |
| Fully open contact | `binary_sensor.gate_open` | Select together with the closed contact |
| Fully closed contact | `binary_sensor.gate_closed` | Select together with the open contact |
| Active state for each sensor | `on` or `off` | Raw HA state with that condition active; set independently |
| Expected response | `movement`, `open`, or `closed` | What the configured action is intended to accomplish |
| Time allowed for movement to start | `10` seconds | Configurable from 1 to 120 seconds |
| Time allowed to reach the end position | `60` seconds | Configurable from 1 to 600 seconds, starting at confirmed movement |

Adjust the timeouts to the measured response and travel times of the gate.
Choosing an expected response does not change the command sent to Home Assistant.
A neutral impulse or toggle should normally use **movement**; select **open** or
**closed** only when that is the intended action. To disable existing feedback,
clear all three sensors and select **movement**.

The monitor subscribes before the command is sent and requires a new
inactive-to-active motion transition. Already-active signals, attribute-only
updates, old events, and recovery from `unknown`/`unavailable` do not confirm a
new movement. Unavailable actuators or feedback prevent dispatch. The `unknown`
state of a button's last-pressed timestamp alone does not mean it is offline.

For **open** or **closed**, confirmation additionally requires a newly active
target contact, an inactive opposite contact, and stopped movement. The final
state must settle for 200 ms; transient overlap of opposite contacts gets the
same grace interval. A stationary gate between the end contacts is a valid
intermediate state, not a confirmed arrival. A gate already at its explicitly
requested target returns **already open/closed** without another command or use.
An already-moving gate or persistent contradictory contacts also block dispatch.

The guest page first waits for feedback, can display confirmed movement while
waiting for the end position, and reports the final outcome separately. A motion
sensor alone never establishes direction. Monitored attempts run independently
of the initial HTTP request; authenticated result polling avoids holding a proxy
connection open for the entire journey. Finished results remain available for up
to five minutes, limited to the latest 200 per guest server.

| Outcome | Use consumed | Successful-use sensor/event |
|---|---|---|
| Rejected before dispatch, or already at the target | No | No |
| Command sent with feedback disabled | Yes | No |
| No new movement before timeout | Yes, unconfirmed | No |
| Movement detected but target not confirmed | Yes, partial | No |
| Configured movement/end-position goal confirmed | Yes, once | Yes |
| Service timeout or cancellation after dispatch | Yes, conservatively | No |

Explicit service errors without observed movement retain the previous behavior
of releasing the reservation. An error after observed movement preserves the
partial confirmation and consumes the attempt. Service calls have a 30-second
deadline so a stalled HA action cannot hold the access point indefinitely.
The integration never sends an automatic retry. After an uncertain dispatched
result or a lost connection, the current page keeps the button disabled and asks
the guest to check the gate. Access points sharing an actuator or feedback entity
are locked together, including across different guest ports.

Feedback must reflect the physical gate. A relay state, button timestamp, or
optimistic cover state is insufficient. A simultaneous external remote control
can still cause a matching transition: without a device command ID, matching
timing is not absolute proof that this guest command caused the movement.

Before relying on feedback, perform a supervised test with normal motion and a
second test with the actual gate controller disconnected while HA remains
running. Verify that the latter never produces a green movement confirmation.
Then verify the configured contact polarities and a complete open/close cycle.

### Link lifecycle and configuration changes

Existing links are bound to the access point's configured entity and action.
Changing either revokes its outstanding links; changing a name, notification
setting, or public URL preserves them. On the first upgrade from a version
without action binding, existing links are adopted for the currently configured
action. Upgrade before changing the action if existing links must be preserved.

Reloading an access point rejects new guest actions and cancels its pending
feedback checks, then finishes use accounting before loading the new manager.
Other access points on the same server continue running. An attempt cancelled
after dispatch is conservatively counted because the device may already have
acted; an attempt cancelled before dispatch consumes nothing. Server shutdown
also drains background operations and removes their state listeners.

Each access point retains at most 200 recent terminal (revoked, expired, or
exhausted) pass records, plus any terminal records still involved in an in-flight
action. Active and scheduled passes are never purged by this retention limit.
The separate activity history remains limited to 200 events.

Unknown entity domains no longer offer every registered service automatically.
An explicitly configured existing custom action remains available when editing
its access point.

### Multiple access points

Each integration entry has its own action, pass storage, defaults, notification
settings, link limits, and public base URL. Access points may share the same local
guest port; Gate Pass then runs one server and routes each scoped link to the
correct fixed action. Existing single-access installations and links created
before version 0.4 are migrated and remain compatible.

For one public hostname, configure the same port and public base URL on every
entry. For separate hostnames, set a different public base URL per entry. Those
hostnames may still route to the same local guest port, or each entry can use a
separate port.

## Reverse proxy

Expose only the dedicated guest server through Cloudflare Tunnel, Nginx,
Caddy, Traefik, or another reverse proxy. A Cloudflare Tunnel route can look
like this:

```text
https://gate.example.com -> http://homeassistant.local:8922
```

Set the integration's public base URL to:

```text
https://gate.example.com
```

A generated link then has this form:

```text
https://gate.example.com/gate-pass/guest/<access_point_id>/<pass_id>/<secret>
```

Use HTTPS externally. Do not forward the guest port directly through your
router. Configure rate limiting at the reverse proxy or Cloudflare because the
integration intentionally does not include a network-level rate limiter.

## Lovelace card

The integration serves its bundled card from the normal Home Assistant web
server. In **Settings -> Dashboards -> Resources**, add:

```text
/gate-pass/gate-pass-card.js?v=0.8.0
```

Select **JavaScript module** as the resource type. Reload the browser or app,
edit a dashboard, and add this manual card:

```yaml
type: custom:gate-pass-card
title: Gate access
icon: mdi:garage-variant
default_name: Link by {user}
default_duration: 1
default_max_uses: 1
presets:
  - name: Parcel delivery
    label: Parcel delivery
    duration_hours: 2
    max_uses: 1
    start_option: now
```

After you create a pass, the card tries to copy the new URL once. Wait for
**Link copied** before pasting. If the browser denies clipboard access, use
**Copy link** or select the URL manually. The QR code remains available.
Clipboard history and device sync may retain this bearer link after the card
clears it. Avoid shared clipboards and revoke any exposed link.

The visual card editor can change the title, icon, default pass name, defaults,
and optional quick presets. The `{user}` placeholder is replaced with the name
of the Home Assistant user who creates the pass.

With multiple access points, leave **Access point** set to **Choose in card** to
show a selector. To create one dedicated card per gate or door, select a fixed
access point in each card's visual editor. In YAML, the equivalent optional
setting is `access_point: <config_entry_id>`.

After an update, change the version in the resource URL to the installed
version and reload the frontend to avoid a cached card bundle.

## Personal gate arrivals

For each access point, an administrator selects **Residents allowed to use
arrivals** and an **Arrival zone** in the integration options. Both are opt-in.
Select an opening-only cover or a button with movement and closed contacts.
Check contact polarities, the zone and the physical safety system before enabling
any rule. Retire overlapping automations before testing on hardware.

Each resident registers the Companion App with their own Home Assistant account,
enables background location and adds this dashboard card using the same JS
resource as the guest card.

```yaml
type: custom:gate-pass-arrival-card
```

A single registered phone is suggested for a new rule. Multiple phones require
an explicit choice. Changing phones leaves activation unchecked. Check the
Android Auto and notification preferences before saving.

Administrators can add **Additional covers for resident arrivals only** in the
access point settings. Each configured resident can select any combination of
these covers and the primary gate. Each cover needs a distinct closed contact
(on when closed). Add open-limit, obstruction and fault sensors as blockers
(on blocks). The cover must report closed, position zero when available,
and the contact and all blockers must agree for at least three seconds.
Optional primary blockers apply only to resident arrivals. Guest links always
keep their original single action.

The card requests selected targets concurrently. A blocked target does not
prevent another one from opening. Additional covers receive one `cover.open_cover`
request each with no automatic retry or closing action. Command delivery
does not confirm movement. Remove obsolete rules before reassigning hardware.
The `gate_pass_arrival` event contains per-target `results`. When calling
`gate_pass.resident_settings`, use the returned `targets` mapping to choose
a nonempty list of IDs. Omitting the list on a new rule selects only the
primary action. Existing single-target rules remain supported.

Choose the phone, optionally require Android Auto, select notification and local
time preferences, enable and save. Equal start/end means all day. Overnight
windows work across midnight. Android Auto and push options require the matching
mobile_app binary sensor and notify entity. Use Reload after changing phones,
select the new registration and save. This changes only Gate Pass. Revoke lost
phone sessions separately. The card shows the last attempt, including blocked
attempts. The event `gate_pass_arrival` contains the entry, user ID and outcome.
A sent command alone does not confirm physical movement.

Rules require an outside GPS update followed by an inside update within 30
minutes. HA state updates must be at most two minutes old and accuracy must be
within 50 m and half the zone radius. Positions close to the boundary do not
trigger. Restart, loss of GPS or saving a rule requires a new outside report.
Sparse background updates can miss arrivals. The minimum interval between
resident attempts at one access point is one minute. Personal cooldowns are
1–1440 minutes and persist across restarts. A changed target, zone ID or revoked
permission clears affected settings on reload.

The authenticated `gate_pass.resident_settings` action reads only the caller's
rules when invoked without fields. Writes require all card fields. Guest link
permissions are independent. Location reports are client-supplied and can be
inaccurate or manipulated. Enable only for trusted users. Gate Pass does not
restrict direct HA control of the underlying device. Never rely on GPS or a
dashboard as your sole access control.


## Home Assistant actions

Gate Pass actions enforce the permissions configured for the selected access
point. Administrators and trusted internal Home Assistant calls retain full
management access; creating a new pass still obeys the access-point link limit.
Allowed non-admin link creators can call `list_access_points`,
`create_pass`, `list_passes`, `list_activity`, and `revoke_pass`, with results
restricted to their own links. Exporting or clearing activity and revoking all
links remain administrator-only.

| Action | Purpose |
|---|---|
| `gate_pass.list_access_points` | Return all loaded access points for cards and automations |
| `gate_pass.create_pass` | Create a pass and return its one-time guest URL |
| `gate_pass.list_passes` | Return currently active passes without secrets |
| `gate_pass.list_activity` | Return the latest persistent activity records |
| `gate_pass.export_activity` | Return the selected activity history as CSV |
| `gate_pass.clear_activity` | Permanently clear the activity history |
| `gate_pass.revoke_pass` | Revoke one pass by ID |
| `gate_pass.revoke_all` | Revoke every active pass |

All access-point-specific actions accept an optional `config_entry_id`. It may
be omitted when exactly one access point is loaded and is required when several
are loaded. `gate_pass.create_pass` also accepts `label`, `duration_hours`,
`max_uses`, and an optional `valid_from` date/time. The complete guest URL is
returned only when the pass is created.

Each access point also creates an active-pass count sensor and a timestamp sensor
for the last physically confirmed successful use. These can be used in dashboards
and automations. From version 0.6, the latter advances only when the configured
feedback goal is confirmed. Older history entries remain visible but cannot
establish a physical confirmation, so this sensor may initially be empty after
upgrading. Unmonitored command delivery no longer updates it.
The last-used sensor always exposes the use count. Its pass-name attribute is
disabled by default because every Home Assistant user with access to that entity
could read it; administrators can explicitly enable it in the integration
options.

`gate_pass_used` now represents a physically confirmed, completed goal and
includes `outcome`, `confirmed`, and `completed`. Other consumed attempts emit
`gate_pass_attempted` with the same fields. Automations that need command attempts
must listen for that event as well. Activity records and CSV exports retain these
fields, separating use-limit accounting from successful movement or arrival.

## Security model

The public browser never sends an entity ID or action name. It can only request
the single action selected by the Home Assistant administrator. Each link is a
bearer credential containing a high-entropy secret; only its SHA-256 hash is
stored.

Anyone with the complete URL can use the pass until it expires, reaches its use
limit, or is revoked. Use HTTPS, short validity periods, one-use passes where
possible, and avoid sharing links through systems that log or preview URLs.

The activity history keeps the latest 200 records. It does not store guest URL
secrets, IP addresses, or browser identifiers. Allowed link creators can read
only activity associated with their own links. Only Home Assistant
administrators can read the complete history, export it, or clear it.

See [SECURITY.md](SECURITY.md) for deployment guidance and vulnerability
reporting.

## Troubleshooting

- **The integration does not start:** Check the Home Assistant log for a guest
  port conflict and select another local guest port.
- **The generated URL is local:** Set the public base URL in the integration
  options and reload the integration.
- **The card does not appear:** Verify the dashboard resource URL and perform a
  hard refresh after updating its version query.
- **The public page loads but the action fails:** Verify that the configured
  entity exists and that the selected Home Assistant action is available.
- **A new link cannot be created because a limit was reached:** Active and
  scheduled links both count. Revoke own unused links or wait for expiry; ask
  an administrator if the access-point total is occupied by other creators.

Open reproducible problems in the
[issue tracker](https://github.com/JayTheG5368/gate-pass-ha/issues). Do not post
guest URLs, secrets, Home Assistant tokens, tunnel credentials, or logs that
contain them.

## Current limitations

- No built-in Cloudflare Access identity check
- Web Share support depends on the browser or Home Assistant companion WebView
- Activity history is limited to the latest 200 records per access point

## Development

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests
python -m ruff check custom_components tests scripts
npm ci
npm run lint
npm test
npm audit --audit-level=high
npm run build
```

The generated card bundle in
`custom_components/gate_pass/frontend/gate-pass-card.js` is committed and must
be rebuilt whenever `frontend/src/gate-pass-card.js` changes.

Maintainers can follow [RELEASING.md](RELEASING.md) to publish a tested GitHub
release.

## License

Gate Pass HA and its original brand assets are released under the [MIT License](LICENSE).
