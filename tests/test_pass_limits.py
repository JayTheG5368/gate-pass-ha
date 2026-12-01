"""Atomic issuance quotas count current and scheduled links without evicting any."""

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from custom_components.gate_pass.const import MAX_ACTIVE_PASSES, TERMINAL_PASS_LIMIT
from custom_components.gate_pass.pass_manager import PassLimitError, PassManager


class SnapshotStorage:
    """Yield while saving so concurrent issuers actually contend on the lock."""

    def __init__(self):
        self.data = None
        self.saves = 0

    async def async_load(self):
        return deepcopy(self.data)

    async def async_save(self, data):
        await asyncio.sleep(0)
        self.data = deepcopy(data)
        self.saves += 1


async def issue(manager, *, owner=None, quota=None, **options):
    return await manager.async_create(
        label="Guest",
        duration_hours=options.pop("duration_hours", 1),
        max_uses=options.pop("max_uses", 1),
        created_by_user_id=owner,
        creator_max_active_passes=quota,
        **options,
    )


@pytest.fixture
def clock():
    return [datetime(2026, 12, 1, 12, tzinfo=timezone.utc)]


async def test_concurrent_issuers_cannot_exceed_access_point_limit(clock):
    storage = SnapshotStorage()
    manager = PassManager(storage, now=lambda: clock[0], max_active_passes=3)
    results = await asyncio.gather(
        *(issue(manager, owner=f"user-{index}") for index in range(12)),
        return_exceptions=True,
    )
    accepted = [item for item in results if not isinstance(item, Exception)]
    rejected = [item for item in results if isinstance(item, PassLimitError)]
    assert len(accepted) == 3
    assert len(rejected) == 9
    assert {(item.reason, item.limit) for item in rejected} == {
        ("access_point_limit", 3)
    }
    assert len(storage.data["passes"]) == 3
    assert len(await manager.async_list_activity()) == 3
    for record, secret in accepted:
        assert (await manager.async_get_valid(record["pass_id"], secret))["active"]


async def test_concurrent_creator_limits_are_separate_and_include_earlier_links(clock):
    storage = SnapshotStorage()
    manager = PassManager(storage, now=lambda: clock[0], max_active_passes=5)
    # Existing owner records count even if issued before quotas were configured.
    await issue(manager, owner="alice")
    attempts = [owner for _ in range(4) for owner in ("alice", "bob")]
    results = await asyncio.gather(
        *(issue(manager, owner=owner, quota=2) for owner in attempts),
        return_exceptions=True,
    )
    assert sum(not isinstance(item, Exception) for item in results) == 3
    rejected = [item for item in results if isinstance(item, PassLimitError)]
    assert len(rejected) == 5
    assert {(item.reason, item.limit) for item in rejected} == {("creator_limit", 2)}
    assert len(await manager.async_list_active(owner_user_id="alice")) == 2
    assert len(await manager.async_list_active(owner_user_id="bob")) == 2
    assert all("alice" not in str(item) and "bob" not in str(item) for item in rejected)
    assert len(await manager.async_list_activity()) == 4


async def test_legacy_admin_and_creator_links_all_occupy_global_capacity(clock):
    storage = SnapshotStorage()
    manager = PassManager(storage, now=lambda: clock[0], max_active_passes=3)
    await issue(manager)
    await issue(manager, owner="administrator")
    await issue(manager, owner="alice", quota=10)
    before = deepcopy(storage.data)
    saves = storage.saves
    for owner, quota in ((None, None), ("administrator", None), ("alice", 100)):
        with pytest.raises(PassLimitError) as error:
            await issue(manager, owner=owner, quota=quota)
        assert (error.value.reason, error.value.limit) == ("access_point_limit", 3)
    assert storage.data == before
    assert storage.saves == saves
    assert len(await manager.async_list_activity()) == 3


@pytest.mark.parametrize(
    "owner,quota,global_limit,reason",
    [
        (None, None, 1, "access_point_limit"),
        ("alice", 1, 3, "creator_limit"),
    ],
)
async def test_scheduled_passes_occupy_capacity_before_activation(
    clock, owner, quota, global_limit, reason
):
    manager = PassManager(
        SnapshotStorage(), now=lambda: clock[0], max_active_passes=global_limit
    )
    await issue(
        manager,
        owner=owner,
        quota=quota,
        valid_from=clock[0] + timedelta(days=1),
    )
    with pytest.raises(PassLimitError) as error:
        await issue(manager, owner=owner, quota=quota)
    assert error.value.reason == reason


@pytest.mark.parametrize("terminal", ["expired", "revoked", "exhausted"])
async def test_terminal_passes_free_both_limits_without_prior_listing(clock, terminal):
    storage = SnapshotStorage()
    manager = PassManager(storage, now=lambda: clock[0], max_active_passes=1)
    old, secret = await issue(manager, owner="alice", quota=1)
    if terminal == "expired":
        clock[0] += timedelta(hours=2)
    elif terminal == "revoked":
        await manager.async_revoke(old["pass_id"])
    else:
        await manager.async_reserve_use(old["pass_id"], secret)
        await manager.async_commit_use(old["pass_id"])
    new, _ = await issue(manager, owner="alice", quota=1)
    records = {record["pass_id"]: record for record in storage.data["passes"]}
    assert not records[old["pass_id"]]["active"]
    assert records[new["pass_id"]]["active"]
    assert len(await manager.async_list_active()) == 1


async def test_expired_history_is_bounded_during_issuance_without_listing(clock):
    storage = SnapshotStorage()
    manager = PassManager(storage, now=lambda: clock[0], max_active_passes=1)
    for _ in range(TERMINAL_PASS_LIMIT + 5):
        newest, _ = await issue(manager)
        clock[0] += timedelta(hours=2)
    # No list, validation, or explicit revoke was needed to retire old records.
    assert len(storage.data["passes"]) == TERMINAL_PASS_LIMIT + 1
    assert sum(bool(item["active"]) for item in storage.data["passes"]) == 1
    assert (
        next(item for item in storage.data["passes"] if item["active"])["pass_id"]
        == newest["pass_id"]
    )


async def test_expired_in_flight_record_remains_available_for_accounting(clock):
    storage = SnapshotStorage()
    manager = PassManager(storage, now=lambda: clock[0], max_active_passes=1)
    old, secret = await issue(manager, owner="alice", quota=1)
    await manager.async_reserve_use(old["pass_id"], secret)
    clock[0] += timedelta(hours=2)
    new, _ = await issue(manager, owner="alice", quota=1)
    committed = await manager.async_commit_use(old["pass_id"])
    assert committed["use_count"] == 1
    assert not committed["active"]
    assert [item["pass_id"] for item in await manager.async_list_active()] == [
        new["pass_id"]
    ]


async def test_lowering_global_limit_on_reload_preserves_every_existing_link(clock):
    storage = SnapshotStorage()
    original = PassManager(storage, now=lambda: clock[0], max_active_passes=3)
    links = [await issue(original, owner="alice") for _ in range(3)]
    await original.async_shutdown()
    limited = PassManager(storage, now=lambda: clock[0], max_active_passes=1)
    await limited.async_load()
    for record, secret in links:
        assert (await limited.async_get_valid(record["pass_id"], secret))["active"]
    assert len(await limited.async_list_active()) == 3
    with pytest.raises(PassLimitError, match="Access point"):
        await issue(limited)
    for record, _ in links[:2]:
        await limited.async_revoke(record["pass_id"])
    with pytest.raises(PassLimitError):
        await issue(limited)
    await limited.async_revoke(links[2][0]["pass_id"])
    await issue(limited)
    assert len(await limited.async_list_active()) == 1


async def test_lowering_creator_limit_only_blocks_new_issuance(clock):
    storage = SnapshotStorage()
    manager = PassManager(storage, now=lambda: clock[0], max_active_passes=5)
    links = [await issue(manager, owner="alice", quota=3) for _ in range(3)]
    with pytest.raises(PassLimitError) as error:
        await issue(manager, owner="alice", quota=1)
    assert error.value.reason == "creator_limit"
    for record, secret in links:
        assert (await manager.async_get_valid(record["pass_id"], secret))["active"]
    await issue(manager, owner="bob", quota=1)
    assert len(await manager.async_list_active()) == 4


async def test_rejected_creation_still_persists_expiry_without_created_activity(clock):
    storage = SnapshotStorage()
    original = PassManager(storage, now=lambda: clock[0], max_active_passes=2)
    expired, _ = await issue(original, duration_hours=0.5)
    live, _ = await issue(original, duration_hours=4)
    await original.async_shutdown()
    limited = PassManager(storage, now=lambda: clock[0], max_active_passes=1)
    await limited.async_load()
    clock[0] += timedelta(hours=1)
    with pytest.raises(PassLimitError):
        await issue(limited)
    records = {record["pass_id"]: record for record in storage.data["passes"]}
    assert not records[expired["pass_id"]]["active"]
    assert records[live["pass_id"]]["active"]
    assert len(await limited.async_list_activity()) == 2


@pytest.mark.parametrize(
    "invalid",
    [
        {"expires_at": "not-a-date"},
        {"use_count": 1, "max_uses": 1},
        {"use_count": "invalid"},
    ],
)
async def test_invalid_or_exhausted_stored_records_do_not_hold_capacity(clock, invalid):
    storage = SnapshotStorage()
    original = PassManager(storage, now=lambda: clock[0], max_active_passes=1)
    old, _ = await issue(original)
    await original.async_shutdown()
    storage.data["passes"][0].update(invalid)
    reloaded = PassManager(storage, now=lambda: clock[0], max_active_passes=1)
    await reloaded.async_load()
    new, _ = await issue(reloaded)
    assert not next(
        item for item in storage.data["passes"] if item["pass_id"] == old["pass_id"]
    )["active"]
    assert [item["pass_id"] for item in await reloaded.async_list_active()] == [
        new["pass_id"]
    ]


@pytest.mark.parametrize(
    "limit",
    [
        True,
        False,
        0,
        -1,
        1.0,
        1.5,
        float("nan"),
        float("inf"),
        "2",
        MAX_ACTIVE_PASSES + 1,
    ],
)
async def test_invalid_quota_arguments_fail_before_issuing_a_pass(limit):
    storage = SnapshotStorage()
    with pytest.raises(ValueError, match="max_active_passes must be an integer"):
        PassManager(storage, max_active_passes=limit)
    manager = PassManager(storage)
    with pytest.raises(
        ValueError, match="creator_max_active_passes must be an integer"
    ):
        await issue(manager, owner="alice", quota=limit)
    assert storage.data is None
    assert await manager.async_list_activity() == []


@pytest.mark.parametrize("owner", [None, "", "  ", 3])
async def test_creator_limit_cannot_be_requested_without_an_authenticated_owner(owner):
    storage = SnapshotStorage()
    manager = PassManager(storage)
    with pytest.raises(ValueError, match="requires a nonempty created_by_user_id"):
        await issue(manager, owner=owner, quota=1)
    assert storage.data is None
