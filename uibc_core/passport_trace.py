"""Read-only orchestration of the evidence already present in a case directory.

This is a *report composer*, not a new source of trust.  It calls six existing
readers and carries their own limits into the output instead of averaging them
into one green tick:

``package``               ``verify.verify`` over a ``.uibc`` package.
``delegation``            ``delegation_chain.judge_record`` (real Ed25519 checks).
``authority_multisig``    ``authority_multisig.verify_multisig`` (distinct authorized Ed25519
                          approvals over action+policy; not secret-shared threshold crypto).
``authority_at_dispatch`` ``authority_at_dispatch.judge_case`` (record-internal).
``action_receipt``        ``action_receipt.audit_receipt(strict_digest=True)``
                          (structural completeness + JCS payload binding only).
``receipt_chain``         ``chain.check_chain`` (link recomputation only).

Segment states are deliberately narrow:

VERIFIED        the segment reader verified its contract (for delegation this
                includes signature checks; for package it is verify PASS within
                verify's own result_scope).
STRUCTURAL_ONLY the reader only checked record shape/links, not a signature or
                an external fact.  This can never become VERIFIED here.
INCONCLUSIVE    the reader could not decide, e.g. an unsigned package.
FAIL            the reader found a violation.
ERROR           the input could not be read as the declared format.
ABSENT          declared in the manifest but the path does not exist.

Overall: any FAIL/ERROR -> FAIL; otherwise any required segment not VERIFIED
-> INCONCLUSIVE; otherwise PASS.  An undeclared segment is ABSENT/not declared.
The report is a manifest of readings, not a claim that the action was correct,
safe, approved in the real world, or observed by an independent party.
"""

from __future__ import annotations

import hashlib
import json
import os

from . import action_receipt as receipt_reader
from . import authority_multisig as multisig_reader
from . import authority_at_dispatch as aad
from . import chain as linear_chain
from . import delegation_chain as dc
from . import verify as verifier

SCHEMA = "uibc-passport-trace/1"
MANIFEST_NAME = "passport-trace.json"
SEGMENTS = ("package", "delegation", "authority_multisig", "authority_at_dispatch",
            "action_receipt", "receipt_chain")
RESULTS = ("PASS", "FAIL", "INCONCLUSIVE")
_STATUS = ("VERIFIED", "STRUCTURAL_ONLY", "INCONCLUSIVE", "FAIL", "ERROR", "ABSENT")


class TraceInputError(ValueError):
    """The trace manifest itself cannot be read."""


def _sha(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _relative(case_dir: str, rel: str) -> str:
    if not isinstance(rel, str) or not rel or os.path.isabs(rel):
        raise TraceInputError("a segment path must be a non-empty relative path: %r" % (rel,))
    path = os.path.abspath(os.path.join(case_dir, rel))
    root = os.path.abspath(case_dir) + os.sep
    if not path.startswith(root):
        raise TraceInputError("segment path escapes the case directory: %r" % (rel,))
    return path


def _segment(name: str, status: str, detail: str, *, data=None, limitations=()):
    return {
        "id": name,
        "status": status,
        "detail": detail[:1000],
        "limitations": list(limitations),
        "data": data,
    }


def _package(path: str) -> dict:
    try:
        report = verifier.verify(path)
    except Exception as exc:  # verify is fail-closed, but keep this report fail-closed too
        return _segment("package", "ERROR", "%s: %s" % (type(exc).__name__, exc))
    result = report.get("result")
    checks = [
        {"id": c.get("id"), "result": c.get("result"), "detail": c.get("detail")}
        for c in report.get("checks", [])
        if isinstance(c, dict)
    ]
    summary = {
        "result": result,
        "result_label": report.get("result_label"),
        "result_scope": report.get("result_scope"),
        "trust_level": report.get("trust_level"),
        "checks": checks,
        "limitations": report.get("limitations", []),
    }
    if result == "PASS":
        return _segment(
            "package", "VERIFIED",
            "verify PASS %s (scope=%s)" % (report.get("result_label"), report.get("result_scope")),
            data=summary,
            limitations=("PASS means no violation observed within verify's scope; "
                         "it is not a claim that the action was correct or safe",),
        )
    if result == "FAIL":
        return _segment("package", "FAIL", "verify FAIL %s" % report.get("result_label"),
                        data=summary)
    return _segment("package", "INCONCLUSIVE",
                    "verify %s %s" % (result, report.get("result_label")), data=summary,
                    limitations=("INCONCLUSIVE does not mean PASS",))


def _delegation(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _segment("delegation", "ERROR", "cannot read delegation record: %s" % exc)
    try:
        verdict = dc.judge_record(record)
    except Exception as exc:  # reader contract: missing members become a refusal, but stay safe
        return _segment("delegation", "ERROR", "%s: %s" % (type(exc).__name__, exc))
    if verdict.get("decision") == "allow":
        return _segment("delegation", "VERIFIED",
                        "delegation chain accepted (%s)" % verdict.get("reason"),
                        data=verdict,
                        limitations=("signature and narrowing checks apply to the supplied record; "
                                     "they do not prove the real-world authority of the root key",))
    return _segment("delegation", "FAIL",
                    "delegation refused: %s (%s)" % (verdict.get("reason"), verdict.get("finding")),
                    data=verdict)


def _authority(path: str) -> dict:
    try:
        verdict = aad.judge_case(path)
    except Exception as exc:
        return _segment("authority_at_dispatch", "ERROR", "%s: %s" % (type(exc).__name__, exc))
    if verdict.get("error"):
        return _segment("authority_at_dispatch", "ERROR", "cannot judge dispatch record: %s" % verdict["error"],
                        data=verdict)
    if verdict.get("decision") == "allow":
        return _segment(
            "authority_at_dispatch", "STRUCTURAL_ONLY",
            "record is internally consistent (authorized); the reader does NOT verify evidence signatures, "
            "the completeness of the revocation source, or that a side effect committed",
            data=verdict,
            limitations=("authority_at_dispatch checks the record against itself and the dispatched bytes; "
                         "the authority evidence is an assertion, not an independently verified fact",),
        )
    return _segment("authority_at_dispatch", "FAIL",
                    "refused: %s (%s)" % (verdict.get("reason"), verdict.get("finding")), data=verdict)


def _authority_multisig(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _segment("authority_multisig", "ERROR", "cannot read multisig record: %s" % exc)
    try:
        report = multisig_reader.verify_multisig(record)
    except Exception as exc:  # noqa: BLE001
        return _segment("authority_multisig", "ERROR", "%s: %s" % (type(exc).__name__, exc))
    if report.get("result") == "PASS":
        return _segment(
            "authority_multisig", "VERIFIED",
            "%d distinct authorized Ed25519 signer(s) met threshold %s over the signed action+policy"
            % (report.get("valid_signers"), report.get("threshold")),
            data=report,
            limitations=("multisig verifies distinct authorized keys' signatures over action+policy; "
                         "it does not prove those key holders are independent/honest, "
                         "nor that the action was executed",),
        )
    return _segment("authority_multisig", "FAIL",
                    "multisig refused: %s" % "; ".join(report.get("reasons", [])[:4]), data=report)


def _receipt_chain(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _segment("receipt_chain", "ERROR", "cannot read chain document: %s" % exc)
    problems, checked = linear_chain.check_chain(doc)
    data = {"problems": list(problems), "checked": checked}
    if problems:
        return _segment("receipt_chain", "FAIL", "linear chain problems: %s" % "; ".join(problems[:3]),
                        data=data)
    return _segment(
        "receipt_chain", "STRUCTURAL_ONLY",
        "%d link(s) recomputed; envelope signatures are NOT verified by check_chain" % checked,
        data=data,
        limitations=("a recomputed link shows continuity of the supplied envelopes, not who signed them "
                     "or that the chain is anchored externally",),
    )


def _action_receipt(path: str) -> dict:
    """Audit a C6 receipt with strict JCS payload binding, still structural only."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            receipt = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _segment("action_receipt", "ERROR", "cannot read action receipt: %s" % exc)
    if not isinstance(receipt, dict):
        return _segment("action_receipt", "ERROR", "action receipt is not an object")
    checks = receipt_reader.audit_receipt(receipt, strict_digest=True)
    rows = [{"name": c.name, "verdict": c.verdict, "reason": c.reason} for c in checks]
    fails = [r for r in rows if r["verdict"] == "fail"]
    unknowns = [r for r in rows if r["verdict"] == "unknown"]
    data = {"checks": rows, "digest_bound": not fails and not unknowns}
    if fails:
        return _segment("action_receipt", "FAIL",
                        "action receipt failed strict audit: %s"
                        % "; ".join("%s=%s" % (r["name"], r["reason"] or "fail") for r in fails[:3]),
                        data=data)
    if unknowns:
        return _segment("action_receipt", "INCONCLUSIVE",
                        "action receipt has missing fields: %s"
                        % "; ".join(r["name"] for r in unknowns[:3]), data=data)
    return _segment(
        "action_receipt", "STRUCTURAL_ONLY",
        "intent/decision/result complete; JCS payload_digest matches; "
        "the receipt is NOT signed here and observed outcome is NOT independently verified",
        data=data,
        limitations=("action_receipt strict payload binding is deterministic digest binding, "
                     "not a signature and not proof that an external effect occurred",),
    )


_READERS = {
    "package": _package,
    "delegation": _delegation,
    "authority_multisig": _authority_multisig,
    "authority_at_dispatch": _authority,
    "action_receipt": _action_receipt,
    "receipt_chain": _receipt_chain,
}


def trace_case(case_dir: str) -> dict:
    """Compose a read-only trace report for one case directory."""
    case_dir = os.path.abspath(case_dir)
    manifest_path = os.path.join(case_dir, MANIFEST_NAME)
    try:
        with open(manifest_path, "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TraceInputError("cannot read %s: %s" % (MANIFEST_NAME, exc)) from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        raise TraceInputError("%s must be an object with schema %r" % (MANIFEST_NAME, SCHEMA))
    required = manifest.get("required", [])
    if not isinstance(required, list) or any(r not in SEGMENTS for r in required):
        raise TraceInputError("required must be a list drawn from %s" % (SEGMENTS,))
    segments = {}
    for name in SEGMENTS:
        rel = manifest.get(name)
        if rel is None:
            segments[name] = _segment(name, "ABSENT", "not declared in manifest")
            continue
        try:
            path = _relative(case_dir, rel)
        except TraceInputError as exc:
            segments[name] = _segment(name, "ERROR", str(exc))
            continue
        if not os.path.exists(path):
            segments[name] = _segment(name, "ABSENT", "declared path does not exist: %s" % rel)
            continue
        segments[name] = _READERS[name](path)
    statuses = [s["status"] for s in segments.values()]
    if any(s in ("FAIL", "ERROR") for s in statuses):
        result = "FAIL"
    elif any(segments[name]["status"] != "VERIFIED" for name in required):
        result = "INCONCLUSIVE"
    else:
        result = "PASS"
    # A PASS requires at least one required VERIFIED segment; an empty
    # `required` list cannot turn a report with no verified evidence into PASS.
    if result == "PASS" and not any(segments[name]["status"] == "VERIFIED" for name in required):
        result = "INCONCLUSIVE"
    return {
        "schema": SCHEMA,
        "kind": "passport-trace",
        "case": os.path.basename(case_dir),
        "manifest_sha256": _sha(manifest),
        "required": list(required),
        "result": result,
        "segments": segments,
        "limitations": [
            "this report composes existing readers; it is not a new signature or an independent attestation",
            "STRUCTURAL_ONLY never satisfies a required segment",
            "package PASS is scoped by verify (see its result_scope/limitations)",
        ],
    }


def exit_code(report: dict) -> int:
    """0 PASS, 1 FAIL, 3 INCONCLUSIVE (the CLI prints this contract)."""
    return {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 3}.get(report.get("result"), 3)
