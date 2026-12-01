# Security policy

Gate Pass HA can trigger a physical access action. Treat every generated guest
URL as a credential and deploy the integration with the same care as a remote
door opener.

## Supported versions

Security fixes are provided for the latest published release. Upgrade to the
latest version before reporting a problem.

## Reporting a vulnerability

Do not disclose security vulnerabilities in a public issue.

Use GitHub's **Security -> Report a vulnerability** option for this repository:

https://github.com/JayTheG5368/gate-pass-ha/security/advisories/new

Include the affected version, Home Assistant version, deployment topology,
reproduction steps, and expected impact. Remove all real guest URLs, secrets,
Home Assistant tokens, credentials, hostnames, and IP addresses.

## Deployment requirements

- Publish the guest server only through an HTTPS reverse proxy or tunnel.
- Do not expose the local guest port with router port forwarding.
- Apply rate limiting and abuse controls at the proxy or Cloudflare layer.
- Prefer short validity periods and one-use passes.
- Revoke links immediately when they are sent to the wrong recipient.
- Avoid analytics, link preview, and logging systems that record full URLs.
- Keep Home Assistant, Gate Pass HA, HACS, and the reverse proxy updated.
- Back up Home Assistant before upgrading the integration.

## Trust boundaries

The configured entity and Home Assistant action are stored server-side and
cannot be selected by a guest. Administrators can optionally authorize selected
Home Assistant users per access point. Those users can create, list, and revoke
only their own passes; bulk management and complete history access remain
administrator-only. Administrators can also limit the validity, finite use
count, and unlimited-use capability available to those users. The complete link
is nevertheless a bearer credential: possession of the URL grants its remaining
access.

The last-used sensor does not expose pass names by default. Enabling that option
makes the latest name visible to every Home Assistant user who can read the
sensor entity.

Gate Pass HA does not provide identity verification, an internal firewall, or
network-level rate limiting. Those controls belong at the reverse proxy and
network layers.

## Link creation limits

Each access point has a configurable limit of 100 active and scheduled links by
default. Each selected non-administrator creator additionally has a limit of
20 own links at that access point. Both settings accept whole numbers from
1 to 10000. The total limit includes links created by administrators and trusted
internal automations; the personal limit applies only to selected
non-administrator creators.

Scheduled links count before activation. Expired, revoked, and exhausted links
do not count. These limits bound the number of outstanding access credentials
and their storage; they are separate from each link's use limit and the retention
of terminal records. Lowering a setting leaves existing links valid and blocks
only new creation until the relevant counts fall below their limits.

Capacity checks and creation share the same server-side lock, preventing
concurrent service calls from bypassing either limit. The card displays the
applicable limits and localized errors, and direct service calls enforce the
same policy. Creators can revoke unused own links or wait for expiry; an
administrator can manage capacity across all creators at an access point.

## Physical feedback and ambiguous attempts

The optional movement/end-contact checks require hardware-backed sensors. They
are not a substitute for the gate controller's obstruction detection or physical
interlocks. Command-derived, optimistic states do not establish that the gate
moved. A matching external remote-control action cannot be distinguished without
a device-provided command identifier.

No unconfirmed result triggers an automatic retry. Dispatched attempts without
a completed confirmation, service timeouts, and shutdown cancellations consume
one use conservatively. An already moving gate blocks another monitored command;
entries sharing an actuator or feedback channel share a lock, even on different
ports. An explicit service error with no observed motion retains the existing
reservation-release behavior; a later error after confirmed movement consumes
the attempt.

The result endpoint authenticates the original pass ID, secret, access point,
and random operation ID. It can return that attempt after the pass is exhausted
or revoked, but cannot authorize another command. Results expire after five
minutes and expose no entity IDs or stored credential hashes.

Keep Home Assistant current: the host supplies the integration's runtime
aiohttp version. Updating `requirements-dev.txt` only updates the test
environment and does not patch the installed Home Assistant server.
