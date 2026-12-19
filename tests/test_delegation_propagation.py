"""G12: multi-hop context propagation and monotonic narrowing."""

from uibc_core import delegation_propagation as dp
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _scope(tools, args, audience, expiry, budget):
    return {"tools": tools, "args": args, "audience": audience,
            "expiry": expiry, "budget": budget}


def test_narrowing_chain_passes():
    chain = [
        {"actor_id": "A", "role": "human",
         "scope": _scope(["t1", "t2"], ["a1"], ["u1"], "2026-12-31T23:59:59Z", 100)},
        {"actor_id": "B", "role": "parent", "act": "A",
         "scope": _scope(["t1"], ["a1"], ["u1"], "2026-12-30T23:59:59Z", 50)},
        {"actor_id": "C", "role": "sub", "act": "B",
         "scope": _scope(["t1"], [], ["u1"], "2026-12-29T23:59:59Z", 20)},
    ]
    checks = dp.check_chain(chain)
    assert all(c.verdict == PASS for c in checks), [(c.name, c.reason) for c in checks]
    report = dp.propagation_report(chain)
    assert report["monotonic_narrowing"] is True


def test_widening_tools_is_fail():
    chain = [
        {"actor_id": "A", "role": "human",
         "scope": _scope(["t1"], [], [], "2026-12-31T23:59:59Z", 100)},
        {"actor_id": "B", "role": "parent", "act": "A",
         "scope": _scope(["t1", "t3"], [], [], "2026-12-30T23:59:59Z", 50)},
    ]
    checks = dp.check_chain(chain)
    assert any(c.verdict == FAIL and "tools" in c.name for c in checks)


def test_later_expiry_is_fail():
    chain = [
        {"actor_id": "A", "role": "human",
         "scope": _scope([], [], [], "2026-12-30T23:59:59Z", 100)},
        {"actor_id": "B", "role": "parent", "act": "A",
         "scope": _scope([], [], [], "2026-12-31T23:59:59Z", 50)},
    ]
    checks = dp.check_chain(chain)
    assert any(c.verdict == FAIL and "expiry" in c.name for c in checks)


def test_budget_exceed_is_fail():
    chain = [
        {"actor_id": "A", "role": "human",
         "scope": _scope([], [], [], "2026-12-31T23:59:59Z", 50)},
        {"actor_id": "B", "role": "parent", "act": "A",
         "scope": _scope([], [], [], "2026-12-30T23:59:59Z", 80)},
    ]
    checks = dp.check_chain(chain)
    assert any(c.verdict == FAIL and "budget" in c.name for c in checks)


def test_act_mismatch_is_fail():
    chain = [
        {"actor_id": "A", "role": "human",
         "scope": _scope([], [], [], "2026-12-31T23:59:59Z", 100)},
        {"actor_id": "B", "role": "parent", "act": "X",
         "scope": _scope([], [], [], "2026-12-30T23:59:59Z", 50)},
    ]
    checks = dp.check_chain(chain)
    assert any(c.verdict == FAIL and "act" in c.name for c in checks)


def test_empty_chain_is_unknown():
    checks = dp.check_chain([])
    assert any(c.verdict == UNKNOWN and "nonempty" in c.name for c in checks)


def test_missing_hop_actor_is_unknown():
    chain = [
        {"actor_id": "A", "role": "human",
         "scope": _scope([], [], [], "2026-12-31T23:59:59Z", 100)},
        {"role": "sub", "act": "A", "scope": _scope([], [], [], "2026-12-30T23:59:59Z", 50)},
    ]
    checks = dp.check_chain(chain)
    assert any(c.verdict == UNKNOWN and "actor" in c.name for c in checks)


def test_timezone_expiry_and_malformed_scope_do_not_widen_or_pass():
    parent = {"actor_id": "A", "role": "human",
              "scope": _scope(["read"], ["a1"], ["u1"], "2026-12-19T10:00:00+08:00", 100)}
    # 03:00Z is 01:00Z later than the parent's 02:00Z expiry: widening.
    child = {"actor_id": "B", "role": "parent", "act": "A",
             "scope": _scope(["read"], ["a1"], ["u1"], "2026-12-19T03:00:00Z", 50)}
    assert any(c.verdict == FAIL and "expiry" in c.name for c in dp.check_chain([parent, child]))
    assert dp.propagation_report([parent, child])["monotonic_narrowing"] is False

    malformed = {"actor_id": "B", "role": "parent", "act": "A",
                 "scope": _scope("write", ["a1"], ["u1"], "2026-12-19T01:00:00Z", 50)}
    assert any(c.verdict == FAIL and "tools" in c.name for c in dp.check_chain([parent, malformed]))
    assert dp.propagation_report([parent, malformed])["monotonic_narrowing"] is False
    assert dp.scope_narrows(parent["scope"], malformed["scope"]) is False

    nan_child = {"actor_id": "B", "role": "parent", "act": "A",
                 "scope": _scope(["read"], ["a1"], ["u1"], "2026-12-19T01:00:00Z", float("nan"))}
    assert any(c.verdict == FAIL and "budget" in c.name for c in dp.check_chain([parent, nan_child]))
    assert dp.scope_narrows(parent["scope"], nan_child["scope"]) is False

    assert any(c.verdict == FAIL for c in dp.check_chain([None]))
    assert dp.propagation_report([None])["monotonic_narrowing"] is False
