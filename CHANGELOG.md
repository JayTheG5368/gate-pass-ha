# Changelog

## 0.8.0 (2026-12-28)

- Configure additional resident-only covers and their contacts in Home Assistant. Residents can select multiple targets for simultaneous arrival requests. Guest actions remain separate.
- Suggest a single owned Companion registration and require confirmation when enabling an arrival rule.
- Copy a newly created guest URL once, show success only after the clipboard write succeeds and keep manual copy and QR sharing available (#45).
- Respect the configured validity and use limits on first render.
- Update the dashboard resource to `/gate-pass/gate-pass-card.js?v=0.8.0` and reload the frontend after upgrading.

## 0.7.0 (2026-12-25)

- Add opt-in personal arrival rules and a German/English dashboard card.
- Restrict phone selection to the caller's Companion registrations. Keep
  resident permissions separate from guest link management.
- Share physical feedback and gate locking with guest operations. Support
  Android Auto, time windows, personal cooldowns and phone notifications.

### Included changes since 0.5.2 (previously planned for 0.6.0)

### Added

- Optional movement, open, and closed binary-sensor feedback with independent
  raw-state polarities and separate reaction/travel timeouts.
- Explicit movement/open/closed goals, fresh-transition validation, plausible
  end-position checks, and tolerance for brief contact overlap.
- Background verification with authenticated result polling, plus shared
  hardware locking across access points and guest ports.
- Distinct command, partial, unconfirmed, and confirmed outcomes in guest pages,
  persistent history, CSV export, notifications, and Home Assistant events.
- Regression coverage for configuration, fresh/stale feedback, both directions,
  unavailable hardware, concurrent links, cancellation, reload, and the guest UI.
- Configurable limits on active and scheduled links: 100 per access point and
  20 per selected non-administrator creator by default, with a range of 1–10000.
  This implements an additional safeguard originally considered in
  [issue #20](https://github.com/JayTheG5368/gate-pass-ha/issues/20).
- Applicable link limits and localized capacity errors in the Lovelace card.

### Changed

- Without configured feedback, report command delivery without claiming motion.
- Only a confirmed completed goal updates the last-successful-use sensor or fires
  `gate_pass_used`; other consumed attempts fire `gate_pass_attempted`.
  Legacy successful-use history is retained but no longer treated as proof of
  physical movement. Review automations listening only for `gate_pass_used`.
- Consume ambiguous dispatched attempts, including service timeouts and shutdown
  cancellation, without granting automatic retries. Preserve movement evidence
  when the HA service subsequently reports an error.
- Bound service calls to 30 seconds; clean pending verification and accounting
  during unload/stop, including workers cancelled before they start.
- Preserve existing links when a link limit is lowered; reject only new creation
  until capacity is available. The access-point total also applies to
  administrators and trusted internal automations. Expired, revoked, and
  exhausted links do not count toward the new limits.

### Maintenance and security

- Enforce link-capacity checks atomically with pass creation, including parallel
  service calls and separate creator quotas.
- Update ESLint, Rollup, and the Terser plugin within their existing major
  versions. Refresh the lockfile to fix the three published advisories affecting
  five development/build packages; npm audit reports no remaining findings.
- Raise the development aiohttp floor to 3.14.4 and update Ruff to 0.16.10.
  Runtime aiohttp remains supplied by Home Assistant.
- Refresh setup-python/setup-node to reviewed v7.1.0 commit pins and make pytest
  fixture-loop scope explicit.

## 0.5.2

- Drain in-flight uses before reloading an access point, including shared guest servers.
- Persist action bindings and revoke existing links when the entity or action changes.
- Restore the guest action button when successful links still have remaining uses.
- Automatically refresh scheduled guest links when their activation time arrives.
- Bound terminal pass storage to 200 recent records and fail closed when detecting unknown domains.
- Add real aiohttp endpoint tests, integration lifecycle regression tests, and executable guest-page tests.
- Update the dependencies and pinned GitHub Actions proposed in PRs #5, #6, #8, #10, #11, #13, #16, #17, #18, and #19; add an npm security audit to CI and release checks.
- Provide an importable main-branch ruleset; repository administrators must activate it separately.


All notable changes to Gate Pass HA are documented here.

## [0.5.1] - 2026-08-03

### Added

- Optional validity, finite-use, and unlimited-use limits for authorized
  non-administrator link creators
- Privacy option for exposing the last-used pass name as a sensor attribute
- Automatic guest-action detection from the selected entity domain, with a
  restricted choice when several entity-only actions are available

### Changed

- Refresh the Lovelace card automatically and queue lifecycle updates that
  arrive while another request is running
- Hide naturally expired or exhausted passes without requiring a manual refresh
- Send notifications to multiple selected devices concurrently

### Security

- Compare browser origins using the configured public scheme, host, and port
- Serialize shared guest-server startup and shutdown per local port
- Keep the last-used pass name out of sensor attributes by default

## [0.5.0] - 2026-07-27

### Added

- Optional per-access-point selection of non-administrator link creators
- Ownership tracking so authorized users see and revoke only their own passes

### Security

- Keep bulk revocation, full activity access, CSV export, and activity clearing
  restricted to Home Assistant administrators
- Exclude internal Home Assistant user IDs from pass and activity responses

## [0.4.0] - 2026-07-19

### Added

- Multiple independently configured access points
- Shared guest-server ports with access-point-scoped public links
- Dynamic access-point selection or fixed access-point cards
- Optional mobile-friendly quick presets in the visual card editor
- Active-pass and last-successful-use Home Assistant sensors per access point
- Configurable notifications for pass creation, use, and revocation
- Optional selection of multiple notification devices per access point
- Administrator-only CSV activity export

### Changed

- Pass storage is separated by config entry and the previous single-instance
  store is copied automatically during upgrade
- Management actions accept an optional `config_entry_id` and require it only
  when multiple access points are loaded

### Security

- Reject malformed and cross-origin browser action requests
- Pin GitHub Actions dependencies to reviewed commits
- Keep action targets and notification services fixed in administrator settings

### Compatibility

- Existing single-access configurations and pre-0.4 guest links remain valid
- Existing single-device notification settings are adopted automatically
- A failed or unavailable notification device does not block other devices
- The new capabilities are optional; a single access point behaves as before

## [0.3.0] - 2026-07-18

### Added

- Persistent administrator-only activity history for pass creation, successful
  use, and revocation
- Activity tab and confirmed history clearing in the Lovelace card
- Optional classic `notify.*` service after a successful guest action
- Device-friendly dropdown populated from registered `notify.*` services, with
  a manual-entry fallback

### Security

- Activity records exclude guest secrets, IP addresses, and browser identifiers
- Notification targets and contents remain fixed in administrator configuration
- Failed notifications do not retry or repeat the configured access action

## [0.2.1] - 2026-07-18

### Added

- Scheduled pass activation with mobile-friendly presets and custom date/time
- Configurable Lovelace card title, icon, and default pass name
- Automatic guest-page light/dark theme and manual theme toggle
- Confirmation before individual pass revocation
- Local Home Assistant brand images for HACS and the integration UI

### Changed

- Improved mobile form controls and card layout
- Improved native browser sharing with clipboard fallback
- Restricted pass management actions to Home Assistant administrators
- Added stricter browser security headers to the public guest server

### Security

- Guest entity and action remain fixed on the server
- Pass secrets are stored only as SHA-256 hashes
- Failed Home Assistant actions no longer consume a pass use

[0.5.1]: https://github.com/JayTheG5368/gate-pass-ha/releases/tag/v0.5.1
[0.5.0]: https://github.com/JayTheG5368/gate-pass-ha/releases/tag/v0.5.0
[0.4.0]: https://github.com/JayTheG5368/gate-pass-ha/releases/tag/v0.4.0
[0.3.0]: https://github.com/JayTheG5368/gate-pass-ha/releases/tag/v0.3.0
[0.2.1]: https://github.com/JayTheG5368/gate-pass-ha/releases/tag/v0.2.1
