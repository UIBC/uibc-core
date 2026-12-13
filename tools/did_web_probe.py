"""Real did:web resolution against documents nobody here controls.

Every did:web test in this repository injects a fetcher, so the transport layer --
`_fetch_bytes` -> `_parse_document` -- had never been run against a byte a host
actually sent. That is the gap this tool closes, and it closes it with evidence
rather than a claim: for each DID it records the URL, the HTTP status, the
Content-Type exactly as received, the byte count, the sha256 of the body, and what
this build made of it.

The list is deliberately mixed. Two hosts publish a real DID document whose id
matches the DID. Two answer a 404 with an HTML page -- the shape that used to
reach `json.loads` and come back as "document is not JSON", which names the wrong
fault: nothing was wrong with the JSON, the host had answered with a web page.

  --run     network. Writes docs/DID-WEB-PROBE.json and docs/DID-WEB-PROBE.md.
  --check   offline. Confirms the stored receipt is internally consistent and
            that every recorded verdict is one the rules allow.

The receipt says who ran it. A live fetch from this machine is a measurement by
this operator, not a third-party attestation, and it is recorded as such.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core import did as didmod  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSON_PATH = os.path.join(ROOT, "docs", "DID-WEB-PROBE.json")
MD_PATH = os.path.join(ROOT, "docs", "DID-WEB-PROBE.md")

#: did, and what the probe expects to happen. An expectation that does not hold is
#: a failure, not a note: a probe that reports whatever it saw has no reading.
PROBES = (
    ("did:web:identity.foundation", "resolved"),
    ("did:web:danubetech.com", "resolved"),
    # 200, and a web page: the soft 404. This one is the reason the Content-Type
    # check exists -- the bytes parse as nothing, and the fault is not the JSON.
    ("did:web:www.zhihu.com", "raised"),
    ("did:web:spruceid.com", "notFound"),
    ("did:web:w3c-ccg.github.io", "notFound"),
)


def _probe(did, timeout):
    record = {"did": did, "url": None, "status": None, "content_type": None,
              "bytes": None, "sha256": None, "transport": None, "resolve": None,
              "document_id": None}
    try:
        response = didmod.did_web_response(did, timeout=timeout)
    except urllib.error.HTTPError as exc:
        record["status"] = exc.code
        try:
            body = exc.read()
        except OSError:
            body = None
        if body:
            record["bytes"] = len(body)
            record["sha256"] = hashlib.sha256(body).hexdigest()
        record["content_type"] = (exc.headers or {}).get("Content-Type")
        record["transport"] = ("http %d: the host answered with a body, and not with a "
                               "DID document" % exc.code)
        record["resolve"] = "notFound"
        return record
    except (urllib.error.URLError, OSError) as exc:
        record["transport"] = "transport failure: %s" % exc
        record["resolve"] = "notFound"
        return record
    record["url"] = response["url"]
    record["status"] = response["status"]
    record["content_type"] = response["content_type"]
    record["bytes"] = response["bytes"]
    record["sha256"] = response["sha256"]
    try:
        document = didmod._parse_document(response["body"], response["content_type"],
                                          response["url"], size_checked=True)
    except didmod.DIDError as exc:
        record["transport"] = "refused: %s" % exc
        record["resolve"] = "raised"
        return record
    record["document_id"] = document.get("id")
    record["transport"] = "parsed as one JSON object"
    if record["document_id"] != did:
        record["resolve"] = "raised"
        record["transport"] += "; document id %r does not match the DID" \
                               % (record["document_id"],)
        return record
    result = didmod.resolve_with_metadata(did, timeout=timeout)
    record["resolve"] = "resolved" if result.ok else result.error
    if not result.ok:
        record["detail"] = result.did_resolution_metadata.get("uibcDetail")
    return record


def run(timeout=20):
    checked_at = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat().replace("+00:00", "Z")
    records = []
    for did, expected in PROBES:
        record = _probe(did, timeout)
        record["expected"] = expected
        record["holds"] = record["resolve"] == expected
        records.append(record)
    receipt = {
        "checked_at": checked_at,
        "operator": "this build's operator, from this machine, over the public "
                    "internet; not a third-party attestation",
        "probes": records,
    }
    with open(JSON_PATH, "w", encoding="utf-8") as handle:
        json.dump(receipt, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    with open(MD_PATH, "w", encoding="utf-8") as handle:
        handle.write(markdown(receipt))
    bad = [r for r in records if not r["holds"]]
    print(json.dumps({"checked_at": checked_at, "probes": len(records),
                      "expectations_not_met": len(bad)}))
    return 0 if not bad else 1


def markdown(receipt):
    lines = [
        "# did:web, resolved against documents nobody here controls",
        "",
        "Written by `tools/did_web_probe.py --run` on %s. %s."
        % (receipt["checked_at"], receipt["operator"]),
        "",
        "| DID | HTTP | Content-Type as received | bytes | sha256 (first 16) | transport | resolve | expected |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for record in receipt["probes"]:
        lines.append("| `%s` | %s | `%s` | %s | `%s` | %s | %s | %s |" % (
            record["did"],
            record["status"] if record["status"] is not None else "—",
            record["content_type"] if record["content_type"] is not None else "—",
            record["bytes"] if record["bytes"] is not None else "—",
            (record["sha256"] or "—")[:16],
            (record["transport"] or "—").replace("|", "/")[:60],
            record["resolve"] or "—",
            record["expected"],
        ))
    lines += [
        "",
        "The sha256 is over the bytes as received, so a reader can tell whether the",
        "document changed since this run without keeping a copy of it. What is not",
        "here: any check of the keys' signatures, any DNS or TLS attestation, and any",
        "claim that these documents are *good* — only that this build read them the",
        "same way a stranger's resolver would have to.",
        "",
    ]
    return "\n".join(lines)


def check():
    if not os.path.exists(JSON_PATH):
        print("missing %s: run --run first" % os.path.relpath(JSON_PATH, ROOT))
        return 1
    with open(JSON_PATH, encoding="utf-8") as handle:
        receipt = json.load(handle)
    problems = []
    if not isinstance(receipt.get("probes"), list) or not receipt["probes"]:
        problems.append("the receipt records no probes")
    allowed_resolve = set(didmod.DID_RESOLUTION_ERRORS) | {"resolved", "raised"}
    allowed_types = set(didmod.DOCUMENT_CONTENT_TYPES)
    for record in receipt.get("probes", []):
        did = record.get("did")
        if not did:
            problems.append("a probe has no did")
            continue
        if record.get("resolve") not in allowed_resolve:
            problems.append("%s: resolve verdict %r is not one this build can emit"
                            % (did, record.get("resolve")))
        if not record.get("holds"):
            problems.append("%s: expectation %r did not hold (got %r)"
                            % (did, record.get("expected"), record.get("resolve")))
        digest = record.get("sha256")
        if record.get("bytes") is not None:
            if not isinstance(digest, str) or len(digest) != 64:
                problems.append("%s: sha256 is not a 64-character digest" % did)
        content_type = record.get("content_type")
        if content_type is not None:
            base = content_type.split(";")[0].strip().lower()
            # A recorded Content-Type need only be a document type when the run
            # resolved: a refusal is exactly what a web page arriving with 200
            # should produce, and the receipt has to be able to say what arrived.
            if record.get("resolve") == "resolved" and base not in allowed_types:
                problems.append("%s: resolved on %r, which is not a document media type"
                                % (did, content_type))
            if "content_type" in record and not base:
                problems.append("%s: recorded an empty Content-Type" % did)
    if "checked_at" not in receipt:
        problems.append("the receipt carries no checked_at")
    if problems:
        for problem in problems:
            print("DID WEB PROBE: %s" % problem)
        return 1
    print("DID WEB PROBE OK: %d probe(s), recorded on %s" %
          (len(receipt["probes"]), receipt["checked_at"]))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true", help="fetch, for real")
    group.add_argument("--check", action="store_true", help="verify the stored receipt")
    parser.add_argument("--timeout", type=int, default=20)
    args = parser.parse_args(argv)
    if args.run:
        return run(timeout=args.timeout)
    return check()


if __name__ == "__main__":
    sys.exit(main())
