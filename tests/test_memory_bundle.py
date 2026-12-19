"""G10: portable memory bundle, tombstones, resurrection probe."""

from uibc_core import memory_bundle as mb
from uibc_core import repro_anchor as ra
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _entry(mid, status=mb.ALIVE):
    return {"memory_id": mid, "content_digest": ra.digest_bytes(mid.encode()),
            "attribution": "agent:01", "citation": "src:01", "version": "v1",
            "status": status}


def _bundle(**over):
    bundle = {
        "bundle_id": "bundle-01", "source_ref": "repo:src", "created_at": "2026-12-18T00:00:00Z",
        "entries": [_entry("m1"), _entry("m2")],
        "tombstones": [],
    }
    bundle.update(over)
    return bundle


def test_valid_bundle_passes():
    checks = mb.verify_bundle(_bundle())
    assert all(c.verdict == PASS for c in checks), [(c.name, c.reason) for c in checks]


def test_duplicate_entry_id_is_fail():
    bundle = _bundle(entries=[_entry("m1"), _entry("m1")])
    checks = mb.verify_bundle(bundle)
    assert any(c.verdict == FAIL and "duplicate" in c.name for c in checks)


def test_resurrection_is_fail():
    bundle = _bundle(
        entries=[_entry("m1", mb.ALIVE)],
        tombstones=[{"memory_id": "m1", "erased_at": "2026-12-17T00:00:00Z",
                     "reason": "erased", "receipt_digest": ra.digest_bytes(b"r")}],
    )
    checks = mb.verify_bundle(bundle)
    assert any(c.verdict == FAIL and "resurrection" in c.name for c in checks)


def test_tombstone_without_receipt_is_fail():
    bundle = _bundle(tombstones=[{"memory_id": "m9", "erased_at": "t", "reason": "x"}])
    checks = mb.verify_bundle(bundle)
    assert any(c.verdict == FAIL and "receipt" in c.name for c in checks)


def test_missing_provenance_is_unknown():
    bundle = _bundle(bundle_id="")
    checks = mb.verify_bundle(bundle)
    assert any(c.verdict == UNKNOWN and "bundle_id" in c.name for c in checks)


def test_missing_status_is_unknown_and_non_dict_does_not_crash():
    entry = _entry("m1")
    del entry["status"]
    tomb = {"memory_id": "m1", "erased_at": "2026-12-17T00:00:00Z",
            "reason": "erased", "receipt_digest": ra.digest_bytes(b"r")}
    checks = mb.verify_bundle(_bundle(entries=[entry], tombstones=[tomb]))
    assert any(c.verdict == UNKNOWN and "status" in c.name for c in checks)
    checks = mb.verify_bundle(_bundle(entries=[None, _entry("m2")], tombstones=[tomb]))
    assert any(c.verdict == FAIL and "entries[0]" in c.name for c in checks)


def test_tombstoned_entry_is_not_alive():
    bundle = _bundle(
        entries=[_entry("m2", mb.TOMBSTONE)],
        tombstones=[{"memory_id": "m2", "erased_at": "2026-12-17T00:00:00Z",
                     "reason": "erased", "receipt_digest": ra.digest_bytes(b"r")}],
    )
    checks = mb.verify_bundle(bundle)
    assert not any(c.verdict == FAIL and "resurrection" in c.name for c in checks)
