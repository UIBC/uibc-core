"""uibc-core runtime hooks (PROPOSAL v0.1) - one-line wrappers so a running
program can record verifiable evidence without hand-writing CLI calls.

Design discipline (same as docs/api-scope.md): these helpers NEVER invent
facts. They only package what actually happened on disk (a file existed,
with this content, at this time). Zero dependencies.

Example:

    from uibc_core.runtime import record_action, seal
    record_action("demo.uibc", "report.txt", note="generated quarterly summary")
    seal("demo.uibc", "owner.key")   # re-seal so the Evidence Root stays valid
"""

import os

from . import cli as ucli


class _Args(object):
    """argparse-Namespace stand-in for direct CLI-function calls."""
    def __init__(self, **kw):
        self.__dict__.update(kw)


def record_action(package, file, action_type="ACTION", note="",
                  media_type=None):
    """Record one action as evidence in an existing package.

    Returns the recorded evidence relative path (from the CLI output).
    Raises the same errors the CLI would (missing package / file).
    """
    if not os.path.isdir(package):
        raise FileNotFoundError("package not found: %s" % package)
    if not os.path.isfile(file):
        raise FileNotFoundError("evidence file not found: %s" % file)
    if media_type is None:
        ext = os.path.splitext(file)[1].lstrip(".").lower()
        media_type = {"txt": "text/plain", "md": "text/markdown",
                      "json": "application/json", "csv": "text/csv",
                      "html": "text/html", "pdf": "application/pdf",
                      "png": "image/png", "jpg": "image/jpeg",
                      "jpeg": "image/jpeg"}.get(ext, "application/octet-stream")
    ucli.cmd_evidence(_Args(path=package, type=action_type, file=file,
                            media_type=media_type, note=note))


def seal(package, key_file=None):
    """Re-seal a package (recompute Evidence Root, write/refresh the HMAC
    seal). Call after every record_action batch so verifiers see a fresh
    root. key_file=None keeps the package unsigned (open-mode only)."""
    if not os.path.isdir(package):
        raise FileNotFoundError("package not found: %s" % package)
    ucli.cmd_submit(_Args(path=package, key=key_file))


def event(package, event_type, actor):
    """Append a lifecycle event (must be a known type: REGISTER/ACTIVATE/
    UPDATE/TRANSFER/DELEGATE/SUSPEND/RESUME/REVOKE/RETIRE)."""
    ucli.cmd_event(_Args(path=package, type=event_type, actor=actor))


def snapshot(package, facts, key_file=None):
    """Convenience: write a JSON facts file and record it as evidence in one
    call. `facts` must be a JSON-serializable dict of what actually happened.

    Anti-fabrication note: this helper timestamps and hashes `facts`, but it
    cannot make `facts` true. Garbage in, garbage notarized.
    """
    import json
    import time
    payload = dict(facts)
    payload.setdefault("recorded_at",
                       time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    path = package + ".snapshot.json" if os.path.isdir(package) \
        else os.path.join(os.path.dirname(package.rstrip("/\\")),
                          "snapshot.json")
    out = os.path.join(package, "snapshots") if os.path.isdir(package) else path
    os.makedirs(out, exist_ok=True)
    fp = os.path.join(out, "snapshot-%d.json" % int(time.time() * 1000))
    with open(fp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, sort_keys=True)
    record_action(package, fp, action_type="ACTION",
                  note=str(payload.get("note", "")), media_type="application/json")
    if key_file:
        seal(package, key_file)
    return fp


def guard_dispatch(record_path, execute, refuse_log=None):
    """Run ``execute`` only after authority_at_dispatch allows the record.

    On deny/error the callable is never invoked. A refusal receipt can be
    written to ``refuse_log`` so blocked attempts still produce evidence.
    This is an in-process guard helper; it is not an OS sandbox and cannot
    stop code that bypasses it.
    """
    import json
    import os
    from . import authority_at_dispatch as aad

    path = record_path
    if os.path.isdir(path):
        path = os.path.join(path, "record.json")
    try:
        report = aad.judge_case(path)
        decision = report.get("decision")
        reason = report.get("reason")
    except Exception as exc:  # noqa: BLE001
        report = {"decision": "deny", "reason": "unreadable_or_error",
                  "finding": type(exc).__name__, "record_digest": None}
        decision, reason = "deny", "unreadable_or_error"
    if decision == "allow":
        try:
            return {"decision": "allow", "executed": True,
                    "report": report, "result": execute()}
        except TimeoutError as exc:
            out = {"decision": "timeout", "executed": True, "outcome": "unknown",
                   "report": report, "error": str(exc)}
            if refuse_log:
                with open(refuse_log, "w", encoding="utf-8", newline="\n") as fh:
                    json.dump({"schema": "uibc-runtime-refusal/1", "blocked": False,
                               "reason": "timeout", "outcome": "unknown", "report": report,
                               "note": "callable raised TimeoutError after dispatch began; "
                                       "action may have partially executed, effect unknown"},
                              fh, ensure_ascii=False, indent=2, sort_keys=True)
                out["refuse_log"] = refuse_log
            return out
    out = {"decision": "deny", "executed": False, "report": report}
    if refuse_log:
        with open(refuse_log, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"schema": "uibc-runtime-refusal/1", "blocked": True,
                       "reason": reason, "report": report,
                       "note": "refusal receipt written by runtime.guard_dispatch; "
                               "callable was not invoked"}, fh, ensure_ascii=False,
                      indent=2, sort_keys=True)
        out["refuse_log"] = refuse_log
    return out
