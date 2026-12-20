"""C8: cascade revocation completeness."""

from uibc_core import cascade_revocation as cr
from uibc_core.release_gate import UNKNOWN, FAIL


def _chain(root_status="active", child_status="active", enforce=True):
    return [
        {"id": "a", "parent": "root", "status": root_status, "enforce_at_execution": enforce},
        {"id": "b", "parent": "a", "status": child_status, "enforce_at_execution": enforce},
    ]


def test_active_chain_complete():
    checks = cr.audit_chain(_chain())
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    assert cr.cascade_report(_chain())["complete"] is True


def test_descendant_under_revoked_is_fail():
    chain = _chain(root_status="revoked", child_status="active")
    checks = cr.audit_chain(chain)
    assert any(c.verdict == FAIL and "cascade" in c.name for c in checks)
    assert cr.cascade_report(chain)["invalid_descendants"] == 1


def test_unknown_status_is_fail():
    chain = _chain()
    chain[0]["status"] = "ghost"
    checks = cr.audit_chain(chain)
    assert any(c.verdict == FAIL and "status" in c.name for c in checks)


def test_execution_recheck_disabled_is_fail():
    chain = _chain(enforce=False)
    checks = cr.audit_chain(chain)
    assert any(c.verdict == FAIL and "execution_recheck" in c.name for c in checks)


def test_missing_execution_recheck_is_unknown():
    chain = _chain()
    del chain[0]["enforce_at_execution"]
    checks = cr.audit_chain(chain)
    assert any(c.verdict == UNKNOWN and "execution_recheck" in c.name for c in checks)


def test_empty_chain_is_unknown():
    checks = cr.audit_chain([])
    assert any(c.verdict == UNKNOWN for c in checks)
    assert cr.cascade_report({})["complete"] is False


def test_duplicate_id_dangling_parent_and_leaf_without_recheck_are_rejected():
    duplicate = [
        {"id": "a", "parent": "root", "status": "revoked", "enforce_at_execution": True},
        {"id": "b", "parent": "a", "status": "active", "enforce_at_execution": True},
        {"id": "a", "parent": "root", "status": "active", "enforce_at_execution": True},
    ]
    assert any(c.verdict == FAIL and "duplicate" in c.reason for c in cr.audit_chain(duplicate))
    assert cr.cascade_report(duplicate)["complete"] is False

    dangling = [{"id": "a", "parent": "missing", "status": "active", "enforce_at_execution": True}]
    assert any(c.verdict == UNKNOWN and "dangling" in c.name for c in cr.audit_chain(dangling))
    assert cr.cascade_report(dangling)["complete"] is False

    leaf = _chain()
    leaf[1]["enforce_at_execution"] = False
    assert any(c.verdict == FAIL and "execution_recheck" in c.name for c in cr.audit_chain(leaf))
    assert cr.cascade_report(leaf)["complete"] is False
