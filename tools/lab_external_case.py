"""Run an outside submission on our bench, and report the difference from its own numbers.

Why this file exists
--------------------
People send us claims: "our receipt verifies", "our vectors pass", "your rule is too strict
for our tree". A reply that quotes a result we obtained is worth little unless three things
are visible in the same place: what the submitter asserted, what we measured, and which
environment we measured it in. Without the third, a disagreement cannot be told apart from
a machine that lacks a tool.

So the bench does four things per submission, and refuses to smooth any of them:

  1. records the claim as the submitter stated it, unedited, with the bytes it pointed at;
  2. probes the environment and stores a fingerprint - if the fingerprint is new, it is
     added to the environment library, because an environment we have never measured in
     cannot be reported as "passing" or "failing" without saying so;
  3. runs the declared plan, capturing exit codes and output;
  4. compares claim against measurement per item and labels every item with the four-value
     observation vocabulary of draft-zhao-agent-verdict-record-02 - measured_pass,
     measured_fail, verifier_absent (with a reason code), not_measured - and never with a
     boolean.

A submission whose claim disagrees with the measurement yields DISAGREEMENT, not pass. That
is the whole point: the bench is only useful if it can contradict its input.

  python tools/lab_external_case.py run --submission lab/external/<id>.json
  python tools/lab_external_case.py wall            # rebuild lab/runs/<date>/external/index.html
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import platform
import shutil
import subprocess
import sys

__version__ = "uibc-lab-external-v0"

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LAB = os.path.join(ROOT, "lab")
ENVS = os.path.join(LAB, "envs")
SUBS = os.path.join(LAB, "external")
RUNS = os.path.join(LAB, "runs")

LAYERS = ("registry", "evidence", "gates")
ABSENCE_CODES = ("no_verifier_available", "verifier_crashed", "input_not_fetched",
                 "requirement_not_applicable", "checked_and_failed")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _out(*parts: str) -> str:
    return os.path.join(*parts)


# --------------------------------------------------------------------------- environment
def probe() -> dict:
    """What this machine can and cannot measure. Recorded, never assumed."""
    import importlib.util

    def mod(name, attr=None):
        try:
            m = __import__(name)
            return getattr(m, attr) if attr else getattr(m, "__version__", "present")
        except Exception:
            return None

    openssl = shutil.which("openssl")
    openssl_version = None
    if openssl:
        try:
            openssl_version = subprocess.run([openssl, "version"], capture_output=True,
                                             text=True, timeout=15).stdout.strip()
        except Exception:
            openssl_version = "present-but-failed"
    fp = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "machine": platform.machine(),
        "openssl_cli": bool(openssl),
        "openssl_version": openssl_version,
        "cryptography": mod("cryptography"),
        "pytest": mod("pytest"),
        "ml_dsa_available": None,
    }
    try:
        from cryptography.hazmat.primitives.asymmetric import mldsa  # noqa: F401
        fp["ml_dsa_available"] = True
    except Exception:
        fp["ml_dsa_available"] = False
    key = hashlib.sha256(json.dumps({k: fp[k] for k in
                                     ("platform", "python", "machine", "openssl_cli",
                                      "cryptography", "ml_dsa_available")},
                                    sort_keys=True).encode()).hexdigest()[:16]
    fp["fingerprint"] = key
    return fp


def register_env(fp: dict) -> dict:
    """Add an unseen environment to the library. First sighting is an event, not a detail."""
    os.makedirs(ENVS, exist_ok=True)
    path = _out(ENVS, "%s.json" % fp["fingerprint"])
    if os.path.exists(path):
        d = json.load(open(path, encoding="utf-8"))
        d["times_seen"] = d.get("times_seen", 1) + 1
        d["last_seen"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return {"new": False, "entry": d, "path": path}
    d = dict(fp)
    d["name"] = "env-%s" % fp["fingerprint"]
    d["first_seen"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    d["times_seen"] = 1
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"new": True, "entry": d, "path": path}


# --------------------------------------------------------------------------- submission
REQUIRED = ("id", "raised_by", "question", "layer", "artefact", "plan", "claim")


def load_submission(path: str) -> dict:
    d = json.load(open(path, encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in d]
    if missing:
        raise SystemExit("submission is missing %s; refused rather than defaulted" % ", ".join(missing))
    if d["layer"] not in LAYERS:
        raise SystemExit("layer %r is not one of %s" % (d["layer"], LAYERS))
    if not isinstance(d["claim"], dict) or not d["claim"]:
        raise SystemExit("claim must be a non-empty object: the bench compares against it")
    if not d["plan"]:
        raise SystemExit("plan must contain at least one command")
    return d


def check_artefact(art: dict) -> dict:
    """The bytes the submitter pointed at, or a reason code saying why we do not have them."""
    if isinstance(art, str):
        art = {"path": art}
    p = art.get("path")
    want = art.get("sha256")
    if not p or not os.path.exists(p if os.path.isabs(p) else os.path.join(ROOT, p)):
        return {"label": "verifier_absent", "code": "input_not_fetched",
                "detail": "artefact not present at %r" % p}
    full = p if os.path.isabs(p) else os.path.join(ROOT, p)
    got = sha256_file(full)
    if want and want != got:
        return {"label": "measured_fail", "code": "checked_and_failed",
                "detail": "declared sha256 %s but bytes are %s" % (want[:16], got[:16]),
                "path": full, "sha256": got}
    return {"label": "measured_pass", "code": None, "detail": "bytes as declared",
            "path": full, "sha256": got}


def run_plan(plan, outdir: str) -> list:
    rows = []
    for i, cmd in enumerate(plan):
        cmd = cmd if isinstance(cmd, list) else [cmd]
        exe = cmd[0]
        if exe in ("python", "python3") or exe.endswith("python.exe"):
            cmd = [sys.executable] + cmd[1:]
        try:
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=600)
            rec = {"index": i, "command": " ".join(cmd), "exit": r.returncode,
                   "stdout": r.stdout[-4000:], "stderr": r.stderr[-2000:]}
            open(_out(outdir, "cmd%02d.out" % i), "w", encoding="utf-8").write(r.stdout)
            open(_out(outdir, "cmd%02d.err" % i), "w", encoding="utf-8").write(r.stderr)
        except FileNotFoundError:
            rec = {"index": i, "command": " ".join(cmd), "label": "verifier_absent",
                   "code": "no_verifier_available", "stdout": "", "stderr": ""}
        except subprocess.TimeoutExpired:
            rec = {"index": i, "command": " ".join(cmd), "exit": 124,
                   "label": "not_measured", "code": "verifier_crashed",
                   "stdout": "", "stderr": "timeout"}
        rows.append(rec)
    return rows


# --------------------------------------------------------------------------- comparison
def compare(claim: dict, artefacts: dict, runs: list, env: dict) -> dict:
    """Item by item: what was claimed, what was measured, and which it is.

    Nothing here is allowed to fall back to a boolean. An item we could not measure is
    `verifier_absent` with a code, and an item whose measurement differs from the claim is
    `measured_fail` with both numbers kept.
    """
    items = []

    # 1. byte identity of the artefact the claim is about
    items.append({
        "item": "artefact_bytes",
        "claimed": claim.get("artefact_sha256", "(not stated)"),
        "measured": artefacts.get("sha256") or "-",
        "label": artefacts["label"],
        "code": artefacts.get("code"),
        "note": artefacts["detail"],
    })

    # 2. exit status of each declared command
    for i, r in enumerate(runs):
        want = claim.get("exit", {})
        want_i = want.get("all") if isinstance(want, dict) else None
        if isinstance(want, dict) and str(i) in want:
            want_i = want[str(i)]
        if r.get("label") == "verifier_absent":
            items.append({"item": "command_%d_exit" % i, "claimed": want_i, "measured": None,
                          "label": "verifier_absent", "code": r.get("code"),
                          "note": r["command"]})
            continue
        if want_i is None:
            items.append({"item": "command_%d_exit" % i, "claimed": "(not stated)",
                          "measured": r.get("exit"), "label": "measured_pass",
                          "code": None, "note": r["command"]})
            continue
        same = r.get("exit") == want_i
        items.append({"item": "command_%d_exit" % i, "claimed": want_i, "measured": r.get("exit"),
                      "label": "measured_pass" if same else "measured_fail",
                      "code": None if same else "checked_and_failed",
                      "note": r["command"]})

    # 3. the submitter's substantive numbers
    for k, want in claim.items():
        if k in ("exit", "artefact_sha256"):
            continue
        got = measure_named(k, runs, env, {"artefact_path": artefacts.get("path")})
        if got is None:
            items.append({"item": k, "claimed": want, "measured": None,
                          "label": "verifier_absent", "code": "no_verifier_available",
                          "note": "no measurement is defined for %r in this bench" % k})
            continue
        same = got == want
        items.append({"item": k, "claimed": want, "measured": got,
                      "label": "measured_pass" if same else "measured_fail",
                      "code": None if same else "checked_and_failed",
                      "note": "" if same else "claimed %r, measured %r" % (want, got)})

    labels = [i["label"] for i in items]
    if "measured_fail" in labels:
        verdict = "DISAGREEMENT"
    elif "verifier_absent" in labels or "not_measured" in labels:
        verdict = "NOT_EVALUABLE"
    else:
        verdict = "AGREEMENT"
    return {"items": items, "verdict": verdict,
            "counts": {l: labels.count(l) for l in ("measured_pass", "measured_fail",
                                                    "verifier_absent", "not_measured")}}


NAMED = {
    # measured from the bench's own runs, not from the claim
    "encodings_accepted": ("tool", "proof_byte_form"),
    "one_command": ("exit", 0),
}


def _proof_forms(path: str):
    """How many byte forms of this receipt's inclusion proof reach its declared root.

    A measurement, not an opinion. The hash encodings are taken from the receipt's own
    `node_encoding` / `leaf_encoding` declarations - the producer's code is never imported -
    and the four readings below are the ones an implementer can actually disagree about:
    whether an entry whose position is not a side participates, and whether order matters.
    """
    import json as _j
    import re as _re
    import hashlib as _h

    try:
        r = _j.load(open(path, encoding="utf-8"))
    except Exception:
        return None

    mp = None
    stack = [r]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            if "siblings" in o and ("root_sha256" in o or "root" in o):
                mp = o
                break
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    if not mp:
        return None
    sibs = mp["siblings"]
    leaf = bytes.fromhex(mp["leaf_sha256"])
    root = bytes.fromhex(mp.get("root_sha256") or mp.get("root"))
    node_decl = mp.get("node_encoding", "")
    m = _re.search(r'sha256\(b?"([^"]*)"\s*\|\|\s*left\s*\|\|\s*right', node_decl or "")
    prefix = m.group(1).encode() if m else b""
    if not m and node_decl:
        return None  # declared node encoding is not one we can recompute; say so, never guess

    def node(l, rr):
        return _h.sha256(prefix + l + rr).digest()

    def fold(entries, side_aware):
        cur = leaf
        for e in entries:
            h = bytes.fromhex(e["sha256"] if isinstance(e, dict) else e)
            pos = (e.get("position") if isinstance(e, dict) else "right") or "right"
            if side_aware and pos not in ("left", "right"):
                continue  # a marker that does not participate
            if pos == "left":
                cur = node(h, cur)
            else:
                cur = node(cur, h)
        return cur

    readings = {
        "position-aware, as received": (list(sibs), True),
        "position-blind, as received": (list(sibs), False),
        "position-aware, reversed": (list(reversed(sibs)), True),
        "position-blind, reversed": (list(reversed(sibs)), False),
    }
    ok = [name for name, (e, aware) in readings.items() if fold(e, aware) == root]
    return {"accepted_forms": len(ok), "forms": ok,
            "readings": {k: (fold(e, a) == root) for k, (e, a) in readings.items()}}


def measure_named(key: str, runs: list, env: dict, ctx: dict | None = None):
    """A small, explicit table of things the bench can actually measure by name.

    Keys that are not in the table are refused with `no_verifier_available` rather than
    guessed - a bench that invents a measurement is worse than one that says it cannot.
    """
    if key == "proof_forms_folding_to_root":
        p = (ctx or {}).get("artefact_path")
        if not p or not os.path.exists(p):
            return None
        got = _proof_forms(p)
        return got["accepted_forms"] if got else None
    if key == "encodings_accepted":
        # the R9 fixture states it: exactly one accepted means the count is 1
        out = "\n".join(r.get("stdout", "") for r in runs)
        if "accepted forms: 1" in out:
            return 1
        if "accepted forms:" in out:
            seg = out.split("accepted forms:", 1)[1].split("|", 1)[0].strip()
            try:
                return int(seg)
            except ValueError:
                return None
        return None
    if key == "ml_dsa_available":
        return env.get("ml_dsa_available")
    if key == "openssl_cli":
        return env.get("openssl_cli")
    return None


# --------------------------------------------------------------------------- output
def write_report(sub: dict, env_info: dict, artefacts: dict, runs: list, cmp: dict, outdir: str) -> str:
    lines = ["# External submission on the bench: %s" % sub["id"], ""]
    lines.append("- raised by: %s" % sub["raised_by"])
    lines.append("- arrived: %s" % sub.get("arrived", "(not stated)"))
    lines.append("- layer: %s" % sub["layer"])
    lines.append("- artefact: %s" % (sub["artefact"] if isinstance(sub["artefact"], str)
                                     else sub["artefact"].get("path")))
    lines.append("- question: %s" % sub["question"])
    if sub.get("claim_source"):
        lines.append("- where the claim comes from: %s" % sub["claim_source"])
    if sub.get("control"):
        lines.append("- **this row is a control, not a third party submission**: the claim below is "
                     "our reading of the artefact, labelled so it cannot be mistaken for their words")
    lines.append("- environment: %s (fingerprint %s)%s" % (
        env_info["entry"]["name"], env_info["entry"]["fingerprint"],
        ", first seen today - added to the environment library" if env_info["new"] else ""))
    lines.append("- verdict: **%s**" % cmp["verdict"])
    lines.append("")
    lines.append("## The claim, unedited")
    lines.append("```json")
    lines.append(json.dumps(sub["claim"], ensure_ascii=False, indent=1))
    lines.append("```")
    lines.append("")
    lines.append("## Claim against measurement")
    lines.append("")
    lines.append("| item | claimed | measured | observation | reason code |")
    lines.append("|---|---|---|---|---|")
    for it in cmp["items"]:
        lines.append("| %s | %s | %s | %s | %s |" % (
            it["item"], _cell(it["claimed"]), _cell(it["measured"]), it["label"], it.get("code") or "-"))
    lines.append("")
    lines.append("## What ran")
    for r in runs:
        lines.append("- `%s` → %s" % (r["command"], r.get("exit", r.get("label"))))
    lines.append("")
    lines.append("## What this report does not say")
    lines.append("")
    lines.append("It does not say the submitter is wrong. It says that on %s, against the bytes "
                 "at %s, the items above measured differently from the claim. Where a measurement "
                 "was unavailable the item is `verifier_absent` with a code, not a fail."
                 % (env_info["entry"]["name"], (artefacts.get("sha256") or "-")[:16]))
    text = "\n".join(lines) + "\n"
    p = _out(outdir, "report.md")
    open(p, "w", encoding="utf-8").write(text)
    return p


def _cell(v):
    if v is None:
        return "-"
    s = str(v)
    return s if len(s) <= 40 else s[:37] + "..."


def build_wall(date: str | None = None) -> str:
    """One page listing every external submission we ran, with its verdict. The wall."""
    date = date or dt.datetime.now().strftime("%Y%m%d")
    base = _out(RUNS, date, "external")
    rows = []
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            rj = _out(base, name, "result.json")
            if os.path.exists(rj):
                d = json.load(open(rj, encoding="utf-8"))
                rows.append(d)
    out = ["<!doctype html><meta charset=utf-8><title>UIBC bench — external submissions</title>",
           "<style>body{font:15px/1.6 system-ui;margin:2rem auto;max-width:60rem;padding:0 1rem;"
           "background:#101418;color:#e6edf3}a{color:#58a6ff}td,th{border-bottom:1px solid #30363d;"
           "padding:.4rem .6rem;text-align:left}</style>",
           "<h1>External submissions on the bench</h1>",
           "<p>Every row is a claim someone else made, the verdict our bench reached, and the "
           "environment it was measured in. DISAGREEMENT means our measurement differed from the "
           "claim; NOT_EVALUABLE means part of it could not be measured here, with a reason code.</p>",
           "<table><tr><th>id</th><th>raised by</th><th>verdict</th><th>env</th><th>when</th><th>report</th></tr>"]
    for d in rows:
        sid = html.escape(d["submission"]["id"])
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td><a href='%s/report.md'>report</a></td></tr>" % (
            sid + (" <em>(control)</em>" if d.get("control") else ""),
            html.escape(d["submission"]["raised_by"]),
            html.escape(d["verdict"]), html.escape(d["environment"]),
            html.escape(d["ran_at"]), sid))
    out.append("</table>")
    p = _out(base, "index.html")
    os.makedirs(base, exist_ok=True)
    open(p, "w", encoding="utf-8").write("\n".join(out))
    return p


def cmd_run(argv) -> int:
    if "--submission" not in argv:
        print("usage: lab_external_case.py run --submission lab/external/<id>.json")
        return 2
    sp = argv[argv.index("--submission") + 1]
    sub = load_submission(sp)
    date = dt.datetime.now().strftime("%Y%m%d")
    outdir = _out(RUNS, date, "external", sub["id"])
    os.makedirs(outdir, exist_ok=True)

    fp = probe()
    env_info = register_env(fp)
    artefacts = check_artefact(sub["artefact"])
    runs = run_plan(sub["plan"], outdir)
    cmp = compare(sub["claim"], artefacts, runs, fp)
    rp = write_report(sub, env_info, artefacts, runs, cmp, outdir)

    result = {"submission": {k: sub[k] for k in ("id", "raised_by", "question", "layer")},
              "control": bool(sub.get("control")),
              "environment": env_info["entry"]["name"],
              "environment_new": env_info["new"],
              "verdict": cmp["verdict"], "counts": cmp["counts"],
              "claim": sub["claim"], "claim_source": sub.get("claim_source"),
              "items": cmp["items"],
              "ran_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "artefact_sha256": artefacts.get("sha256"),
              "report": os.path.relpath(rp, ROOT).replace(os.sep, "/")}
    json.dump(result, open(_out(outdir, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    wall = build_wall(date)
    print("%s  verdict=%s  counts=%s" % (sub["id"], cmp["verdict"], cmp["counts"]))
    print("env %s%s" % (env_info["entry"]["name"], " (new, added to library)" if env_info["new"] else ""))
    print("report %s" % result["report"])
    print("wall   %s" % os.path.relpath(wall, ROOT).replace(os.sep, "/"))
    return 0 if cmp["verdict"] == "AGREEMENT" else 1


def main(argv) -> int:
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "run":
        return cmd_run(argv[1:])
    if argv[0] == "wall":
        print(build_wall())
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
