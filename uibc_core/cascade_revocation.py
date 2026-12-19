"""Cascade revocation completeness (C8 / 级联撤销完备性).

Why this exists
---------------
A delegation that is revoked must invalidate every chain that depends on it.
Revocation records and optional cascade evidence record how it was processed,
but the invalidity follows from the revoked ancestor, not from the record.
The prior modules receive a revocation signal (G2) and narrow scope down hops
(G12); neither models descendant invalidation: an alive descendant under a
revoked ancestor is a completeness failure, and revocation must be rechecked
at execution time, not only at approval time.

Node record:
  * `id`      - agent/delegation node identifier;
  * `parent`  - parent node id; genesis is `root`/None/empty;
  * `status`  - `active` | `revoked` | `suspended`.

Rules:
  * missing id/parent -> UNKNOWN; unknown status -> FAIL;
  * a descendant whose ancestor is revoked but is still active -> FAIL;
  * execution-time recheck flag absent -> UNKNOWN;
  * this module audits the recorded tree only. It does not contact a status
    server or verify a signature.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = ["cascade_report", "audit_chain"]

GENESIS = ("root", None, "")
STATUSES = ("active", "revoked", "suspended")


def _ancestors(node_id: str, nodes: dict) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    cur = nodes.get(node_id, {}).get("parent")
    while cur and cur not in GENESIS and cur not in seen:
        seen.add(cur)
        out.append(cur)
        cur = nodes.get(cur, {}).get("parent")
    return out


def audit_chain(chain: list[dict]) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(chain, list) or not chain:
        return [Check("chain:nonempty", UNKNOWN, "no delegation nodes")]

    nodes: dict[str, dict] = {}
    for i, node in enumerate(chain):
        where = "node[%d]" % i
        if not isinstance(node, dict):
            checks.append(Check(where, FAIL, "node must be an object"))
            continue
        nid = node.get("id")
        if not nid:
            checks.append(Check(where + ":id", UNKNOWN, "node id absent"))
        elif nid in nodes:
            checks.append(Check(where + ":id", FAIL, "duplicate node id %r" % (nid,)))
        else:
            nodes[nid] = node
        if node.get("status") not in STATUSES:
            checks.append(Check(where + ":status", FAIL,
                                "unknown status %r" % (node.get("status"),)))
        if node.get("parent") is None and i != 0:
            checks.append(Check(where + ":parent", UNKNOWN, "parent absent"))

    for nid, node in nodes.items():
        seen: set[str] = set()
        cur = node.get("parent")
        while cur and cur not in GENESIS:
            if cur == nid or cur in seen:
                checks.append(Check("chain:cycle:" + str(nid), FAIL, "parent cycle at %r" % (cur,)))
                break
            if cur not in nodes:
                checks.append(Check("chain:dangling:" + str(nid), UNKNOWN,
                                    "parent %r not present" % (cur,)))
                break
            seen.add(cur)
            anc = nodes[cur]
            if anc.get("status") == "revoked" and node.get("status") != "revoked":
                checks.append(Check("cascade:" + nid, FAIL,
                                    "descendant still %s under revoked ancestor %s"
                                    % (node.get("status"), cur)))
            cur = anc.get("parent")
        for ancestor in _ancestors(nid, nodes):
            # kept for the existing per-ancestor reporting order; cycles above
            # are rejected before this loop can rely on it.
            anc = nodes.get(ancestor, {})
            if anc.get("status") == "revoked" and node.get("status") != "revoked":
                if not any(c.name == "cascade:" + nid for c in checks):
                    checks.append(Check("cascade:" + nid, FAIL,
                                        "descendant still %s under revoked ancestor %s"
                                        % (node.get("status"), ancestor)))

    for i, node in enumerate(chain):
        if not isinstance(node, dict):
            continue
        where = "chain:execution_recheck[%s]" % node.get("id", i)
        flag = node.get("enforce_at_execution")
        if flag is None:
            checks.append(Check(where, UNKNOWN, "execution-time recheck flag absent"))
        elif flag is not True:
            checks.append(Check(where, FAIL, "revocation not rechecked at execution time"))
        else:
            checks.append(Check(where, PASS, ""))

    return checks


def cascade_report(chain: list[dict]) -> dict:
    """Plain-data report: invalid descendants and cascade completeness."""
    if not isinstance(chain, list) or not chain:
        return {"invalid_descendants": 0, "complete": False}

    checks = audit_chain(chain)
    invalid = sum(1 for c in checks if c.name.startswith("cascade:") and c.verdict == FAIL)
    complete = bool(checks) and all(c.verdict == PASS for c in checks)
    return {"invalid_descendants": invalid, "complete": complete}
