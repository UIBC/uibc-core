"""Threat model catalogue: threats, mitigations, and honest open status (G6 / LGD-III).

Why this exists
---------------
A trust system needs an explicit threat model: which attacks are in scope, and
which mitigation probe covers each. The prior code scatters red-team probes
across fixtures without a catalogue that names the threat they answer for.
This module keeps the catalogue and refuses to close a threat that has no
mitigation on record. A missing mitigation is reported `open`, not papered
over as covered.

Threat record:
  * `id`           - stable threat identifier;
  * `family`       - one of the declared families;
  * `description`  - what the threat is;
  * `mitigations`  - probe/artifact references that answer it;
  * `status`       - `covered` (mitigation on record), `partial` (some
                     mitigation, gaps named), `open` (no mitigation yet).

Rules:
  * unknown family or status, duplicated id -> ``FAIL``;
  * `covered` with an empty mitigation list -> ``FAIL`` (a covered threat
    must point at its probe);
  * a family with no listed threat is named as incomplete;
  * this module audits the catalogue only. It does not run the probes; a
    probe's own verdict is produced where that probe executes.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = ["STATUSES", "audit_catalogue", "open_threats"]

STATUSES = ("covered", "partial", "open")


def audit_catalogue(catalogue: dict) -> list[Check]:
    checks: list[Check] = []
    families = catalogue.get("families")
    threats = catalogue.get("threats")

    if not isinstance(families, list) or not families:
        checks.append(Check("catalogue:families", UNKNOWN, "families absent"))
        families = []
    if not isinstance(threats, list):
        return checks + [Check("catalogue:threats", FAIL, "threats must be a list")]

    known_families = set(families)
    seen_ids: set[str] = set()
    present_families: set[str] = set()

    for i, threat in enumerate(threats):
        where = "threat[%d]" % i
        if not isinstance(threat, dict):
            checks.append(Check(where, FAIL, "threat must be an object"))
            continue
        tid = threat.get("id")
        family = threat.get("family")
        status = threat.get("status")
        mitigations = threat.get("mitigations", [])

        if not isinstance(tid, str) or not tid.strip():
            checks.append(Check(where + ":id", UNKNOWN, "threat id absent"))
        elif tid in seen_ids:
            checks.append(Check(where + ":id", FAIL, "duplicate threat id " + tid))
        else:
            seen_ids.add(tid)

        if family not in known_families:
            checks.append(Check(where + ":family", FAIL, "unknown family %r" % (family,)))
        else:
            present_families.add(family)

        if status not in STATUSES:
            checks.append(Check(where + ":status", FAIL, "unknown status %r" % (status,)))

        refs = [m for m in (mitigations if isinstance(mitigations, list) else [])
                if isinstance(m, str) and m.strip()]
        if status == "covered" and not refs:
            checks.append(Check(where + ":mitigation", FAIL,
                                 "covered threat has no mitigation probe"))
        if status in ("covered", "partial"):
            checks.append(Check(where + ":mitigation", PASS if refs else UNKNOWN,
                                 "" if refs else "mitigation list empty"))

    missing_families = sorted(known_families - present_families)
    if missing_families:
        checks.append(Check("catalogue:family-coverage", UNKNOWN,
                            "no threat listed for: " + ", ".join(missing_families)))
    elif known_families:
        checks.append(Check("catalogue:family-coverage", PASS, ""))
    return checks


def open_threats(catalogue: dict) -> list[dict]:
    """Threats not marked covered (partial, open, unknown or missing), in order."""
    out = []
    for t in catalogue.get("threats", []):
        if not isinstance(t, dict):
            continue
        if t.get("status") == "covered":
            mitigations = t.get("mitigations")
            if (isinstance(mitigations, list)
                    and any(isinstance(m, str) and m.strip() for m in mitigations)):
                continue
        out.append(t)
    return out
