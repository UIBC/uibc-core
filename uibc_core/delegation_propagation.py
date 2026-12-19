"""Multi-hop delegation context propagation and monotonic narrowing (G12 / U2).

Why this exists
---------------
A delegation chain that reads only "is this leaf still inside the root grant"
does not check how authority travels hop by hop. In a multi-hop context the
authorization context must propagate with each hop: who acted, on whose
behalf, and which scope was carried over. Scope must narrow monotonically
down the chain; widening at any hop is a violation.

Hop record:
  * `actor_id`  - identifier of the party at this hop;
  * `role`      - one of `human`, `root`, `parent`, `sub`, `rs`;
  * `scope`     - {tools, args, audience} lists, `expiry` (ISO-8601 UTC),
    `budget` (number);
  * `act`       - optional parent actor this hop acts on behalf of.

Narrowing rules (child hop vs its parent):
  * each child list is a subset of the parent list;
  * child expiry is not later than the parent expiry;
  * child budget is not greater than the parent budget.

This module checks the local context only. It does not verify signatures,
resolve keys, or contact a registry; those belong to the identity/verifier
path. A missing hop/scope is ``UNKNOWN``; a detected widening is ``FAIL``.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = [
    "ROLES",
    "check_chain",
    "scope_narrows",
    "propagation_report",
]

ROLES = ("human", "root", "parent", "sub", "rs")
_LIST_KEYS = ("tools", "args", "audience")


def _valid_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


def _subset(child: object, parent: object) -> bool:
    if not _valid_list(child) or not _valid_list(parent):
        return False
    return set(child).issubset(set(parent))


def _expiry(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _budget(value: object) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _scope_narrows(parent: dict, child: dict) -> list[Check]:
    checks: list[Check] = []
    for key in _LIST_KEYS:
        p, c = parent.get(key), child.get(key)
        if c is None:
            checks.append(Check("scope:" + key, UNKNOWN, "child scope field absent"))
            continue
        if p is None:
            checks.append(Check("scope:" + key, UNKNOWN, "parent scope field absent"))
            continue
        if not _valid_list(c) or not _valid_list(p):
            checks.append(Check("scope:" + key, FAIL,
                                "widening: %s must be lists of non-empty strings" % key))
        elif not _subset(c, p):
            checks.append(Check("scope:" + key, FAIL,
                                "widening: child %s not subset of parent" % key))
        else:
            checks.append(Check("scope:" + key, PASS, ""))

    p_exp, c_exp = parent.get("expiry"), child.get("expiry")
    if c_exp is None:
        checks.append(Check("scope:expiry", UNKNOWN, "child expiry absent"))
    elif p_exp is None:
        checks.append(Check("scope:expiry", UNKNOWN, "parent expiry absent"))
    else:
        child_exp, parent_exp = _expiry(c_exp), _expiry(p_exp)
        if child_exp is None or parent_exp is None:
            checks.append(Check("scope:expiry", FAIL, "expiry must be an ISO-8601 timestamp"))
        elif child_exp > parent_exp:
            checks.append(Check("scope:expiry", FAIL, "child expiry later than parent"))
        else:
            checks.append(Check("scope:expiry", PASS, ""))

    p_budget, c_budget = parent.get("budget"), child.get("budget")
    if c_budget is None:
        checks.append(Check("scope:budget", UNKNOWN, "child budget absent"))
    elif p_budget is None:
        checks.append(Check("scope:budget", UNKNOWN, "parent budget absent"))
    elif not _budget(c_budget) or not _budget(p_budget):
        checks.append(Check("scope:budget", FAIL, "budget must be numeric"))
    elif c_budget > p_budget:
        checks.append(Check("scope:budget", FAIL, "child budget exceeds parent"))
    else:
        checks.append(Check("scope:budget", PASS, ""))
    return checks


def scope_narrows(parent: dict, child: dict) -> bool:
    """Boolean predicate: child scope is within parent scope on every axis."""
    for key in _LIST_KEYS:
        if not _subset(child.get(key), parent.get(key)):
            return False
    child_exp, parent_exp = _expiry(child.get("expiry")), _expiry(parent.get("expiry"))
    if child_exp is None or parent_exp is None or child_exp > parent_exp:
        return False
    if not _budget(parent.get("budget")) or not _budget(child.get("budget")):
        return False
    if child["budget"] > parent["budget"]:
        return False
    return True


def check_chain(chain: list[dict]) -> list[Check]:
    """Validate a multi-hop delegation chain's context and narrowing."""
    checks: list[Check] = []

    if not isinstance(chain, list):
        return [Check("chain:shape", FAIL, "chain must be a list of hop objects")]
    if not chain:
        return [Check("chain:nonempty", UNKNOWN, "no delegation hops")]

    first = chain[0]
    if not isinstance(first, dict):
        checks.append(Check("chain:root", FAIL, "first hop must be an object"))
        first = {}
    if first.get("role") not in ("human", "root"):
        checks.append(Check("chain:root", FAIL, "first hop must be human/root principal"))
    if not first.get("actor_id"):
        checks.append(Check("chain:root-actor", UNKNOWN, "root actor not named"))

    for i, hop in enumerate(chain):
        where = "hop[%d]" % i
        if not isinstance(hop, dict):
            checks.append(Check("chain:" + where, FAIL, "hop must be an object"))
            continue
        if not hop.get("actor_id"):
            checks.append(Check("chain:" + where + "-actor", UNKNOWN, "actor not named"))
        if hop.get("role") not in ROLES:
            checks.append(Check("chain:" + where + "-role", FAIL,
                                 "unknown role %r" % (hop.get("role"),)))
        scope = hop.get("scope")
        if not isinstance(scope, dict):
            checks.append(Check("chain:" + where + "-scope", UNKNOWN, "scope absent"))
            continue
        if i > 0 and isinstance(chain[i - 1], dict):
            parent_scope = chain[i - 1].get("scope")
            if not isinstance(parent_scope, dict):
                checks.append(Check("chain:" + where + "-parent-scope", UNKNOWN,
                                    "parent scope absent"))
            else:
                checks.extend(_scope_narrows(parent_scope, scope))

    # The act context must point at the immediately preceding hop's actor.
    for i in range(1, len(chain)):
        hop, prev = chain[i], chain[i - 1]
        if not isinstance(hop, dict) or not isinstance(prev, dict):
            continue
        act = hop.get("act")
        if act is None:
            checks.append(Check("chain:hop[%d]-act" % i, UNKNOWN, "act context absent"))
        elif act != prev.get("actor_id"):
            checks.append(Check("chain:hop[%d]-act" % i, FAIL,
                                "act does not match parent actor"))
    return checks


def propagation_report(chain: list[dict]) -> dict:
    """Plain-data report: hop actors, roles, and whether context narrowed."""
    hops = []
    for i, hop in enumerate(chain):
        if not isinstance(hop, dict):
            hops.append({"index": i, "actor_id": None, "role": None, "act": None, "scope": None})
            continue
        hops.append({
            "index": i,
            "actor_id": hop.get("actor_id"),
            "role": hop.get("role"),
            "act": hop.get("act"),
            "scope": hop.get("scope"),
        })
    well_formed = bool(chain) and all(isinstance(hop, dict) for hop in chain)
    narrowed = well_formed and all(
        isinstance(chain[i - 1].get("scope"), dict) and isinstance(hop.get("scope"), dict)
        and scope_narrows(chain[i - 1]["scope"], hop["scope"])
        for i, hop in enumerate(chain) if i > 0)
    return {"hops": hops, "monotonic_narrowing": narrowed}
