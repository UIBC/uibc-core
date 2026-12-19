"""Sponsor/principal/agent binding record (G11 / U2, 有籍).

Why this exists
---------------
A sponsor bond names who bonded the acting agent to a principal: the agent
identity, the sponsor that vouches for it, and the principal it acts for,
with a binding digest over the three. The prior code has identity adapters and
an agent-card receipt that ties an evaluation to a served card, but no
structured sponsor bond and no unbinding/overreach fixture. This module
validates the bond offline; it does not verify a signature or resolve an
identifier against a registry.

Bond record:
  * `principal` - `{id, scheme}` the party the agent acts for;
  * `sponsor`   - `{id, scheme}` the party that vouches for the agent;
  * `agent`     - `{id, scheme}` the acting agent;
  * `relation`  - `sponsor_bonds_agent`;
  * `status`    - `active` / `pending` / `revoked`;
  * `binding_digest` - digest over the three-party tuple;
  * `scope`     - optional powers granted by the bond.

Discipline:
  * a party missing id/scheme is ``UNKNOWN``;
  * a binding digest that does not recompute is ``FAIL``;
  * a revoked bond must carry a revocation reference; a party bound outside
    the declared scope is flagged as overreach.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import digest_obj

__all__ = ["RELATIONS", "STATUSES", "compute_binding_digest", "verify_bond"]

RELATIONS = ("sponsor_bonds_agent",)
STATUSES = ("active", "pending", "revoked")
_PARTIES = ("principal", "sponsor", "agent")


def _party_ok(party: object) -> bool:
    return (isinstance(party, dict)
            and isinstance(party.get("id"), str) and party["id"].strip()
            and isinstance(party.get("scheme"), str) and party["scheme"].strip())


def compute_binding_digest(bond: dict) -> str:
    """Digest over the three-party tuple + relation, order-independent parts."""
    parties = {p: (bond.get(p) or {}) for p in _PARTIES}
    material = {
        "relation": bond.get("relation"),
        "principal": {"id": parties["principal"].get("id"), "scheme": parties["principal"].get("scheme")},
        "sponsor": {"id": parties["sponsor"].get("id"), "scheme": parties["sponsor"].get("scheme")},
        "agent": {"id": parties["agent"].get("id"), "scheme": parties["agent"].get("scheme")},
    }
    return digest_obj(material)


def verify_bond(bond: dict) -> list[Check]:
    checks: list[Check] = []

    for party in _PARTIES:
        record = bond.get(party)
        if not _party_ok(record):
            checks.append(Check("bond:" + party, UNKNOWN, "party id/scheme absent"))
        else:
            checks.append(Check("bond:" + party, PASS, ""))

    relation = bond.get("relation")
    if relation not in RELATIONS:
        checks.append(Check("bond:relation", FAIL, "unknown relation %r" % (relation,)))
    else:
        checks.append(Check("bond:relation", PASS, ""))

    status = bond.get("status")
    if status not in STATUSES:
        checks.append(Check("bond:status", FAIL, "unknown status %r" % (status,)))
    else:
        checks.append(Check("bond:status", PASS, ""))

    recorded = bond.get("binding_digest")
    if not recorded:
        checks.append(Check("bond:digest", UNKNOWN, "binding digest absent"))
    else:
        expected = compute_binding_digest(bond)
        if recorded != expected:
            checks.append(Check("bond:digest", FAIL, "binding digest does not recompute"))
        else:
            checks.append(Check("bond:digest", PASS, ""))

    if status == "revoked":
        if not bond.get("revoked_at"):
            checks.append(Check("bond:revoked_at", UNKNOWN, "revoked bond missing revoked_at"))
        if not (isinstance(bond.get("revocation_ref"), str) and bond["revocation_ref"].strip()):
            checks.append(Check("bond:revocation_ref", UNKNOWN, "revoked bond missing revocation reference"))

    scope = bond.get("scope")
    used = bond.get("used_powers")
    scope_ok = scope is None or (isinstance(scope, list)
                                 and all(isinstance(s, str) and s.strip() for s in scope))
    used_ok = used is None or (isinstance(used, list)
                              and all(isinstance(p, str) and p.strip() for p in used))
    if not scope_ok:
        checks.append(Check("bond:scope", FAIL, "scope must be a list of non-empty strings"))
    if not used_ok:
        checks.append(Check("bond:used_powers", FAIL, "used_powers must be a list of non-empty strings"))
    if scope_ok and used_ok and isinstance(used, list) and used:
        if not isinstance(scope, list) or not scope:
            checks.append(Check("bond:overreach", FAIL, "powers used without a declared scope"))
        else:
            grants = set(scope)
            for power in used:
                if power not in grants:
                    checks.append(Check("bond:overreach:" + power, FAIL,
                                        "power outside the bonded scope"))
    return checks
