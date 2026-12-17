#!/usr/bin/env python3
"""Diff the Java and Python backends endpoint-by-endpoint.

    python scripts/parity.py --java http://localhost:8080 --py http://localhost:8081
    python scripts/parity.py --mutate        # also POST identical edits to BOTH backends

BOTH databases must be in the same state (same versions, same current content), otherwise every
difference below is just divergent history, not a porting bug. Easiest way to guarantee that:
``docker compose down -v && docker compose up -d`` in BOTH repos, then run this once.

Read-only by default. ``--mutate`` creates new versions on the seed document "API Specification"
in BOTH databases (same edits, same order) and diffs the responses, which is what exercises the
diff, severity scoring, rounding and rationale strings. Reset afterwards with
``docker compose down -v`` in both repos.

Lists are sorted before comparison (several queries have no ORDER BY) and numbers are compared
with a tolerance. Keys that legitimately differ between two databases are ignored.
"""

import argparse
import math
import sys

import httpx

API_SPEC = "10000000-0000-0000-0000-000000000001"

# Different databases => different clocks (seed rows get created_at = now()).
ALWAYS_IGNORED = {"createdAt"}
# Freshly generated UUIDs differ per database.
MUTATION_IGNORED = {"versionId", "changeEventId", "newVersionId", "previousVersionId"}

SORT_KEYS = ("affectedFileId", "id", "source", "target", "relationshipType", "versionNumber")

FILE_ENDPOINTS = [
    "/api/files/{file}/impact",
    "/api/files/{file}/graph",
    "/api/files/{file}/versions",
    "/api/files/{file}/candidates",
    "/api/semantic-search/{file}",
]

# Applied in order to API Specification. Seed content:
#   "API v3: payment creation requires idempotency_key and returns payment_intent_id."
MUTATIONS = [
    ("small edit",
     "API v3: payment creation requires idempotency_key and returns payment_intent_id "
     "and payment_status."),
    ("cosmetic only",
     "**API v3**: payment creation requires `idempotency_key` and returns payment_intent_id "
     "and payment_status."),
    ("contract rewrite",
     "API v4: charge creation now uses /v2/charges, requires authorization_token instead of "
     "idempotency_key, and returns charge_id and charge_state.\n"
     "Webhooks report asynchronous capture results through /webhooks.\n"),
]


def strip(x, ignored):
    if isinstance(x, dict):
        return {k: strip(v, ignored) for k, v in x.items() if k not in ignored}
    if isinstance(x, list):
        return [strip(i, ignored) for i in x]
    return x


def normalize(x):
    if isinstance(x, list):
        items = [normalize(i) for i in x]
        if items and all(isinstance(i, dict) for i in items):
            keys = [k for k in SORT_KEYS if all(k in i for i in items)]
            items.sort(key=lambda d: tuple(str(d[k]) for k in keys) or repr(d))
        return items
    if isinstance(x, dict):
        return {k: normalize(v) for k, v in x.items()}
    return x


def diff(a, b, path="$"):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return [] if math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9) else [f"{path}: {a} != {b}"]
    if type(a) is not type(b):
        return [f"{path}: type {type(a).__name__} != {type(b).__name__} ({a!r} vs {b!r})"]
    if isinstance(a, dict):
        out = [f"{path}: key sets differ {sorted(set(a) ^ set(b))}"] if set(a) != set(b) else []
        for k in set(a) & set(b):
            out += diff(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [
            d
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for d in diff(x, y, f"{path}[{i}]")
        ]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def compare(label, rj, rp, ignored) -> bool:
    if rj.status_code != rp.status_code:
        print(f"FAIL {label}: status {rj.status_code} (java) vs {rp.status_code} (py)")
        return False
    problems = diff(normalize(strip(rj.json(), ignored)), normalize(strip(rp.json(), ignored)))
    if problems:
        print(f"FAIL {label}")
        for p in problems[:12]:
            print("   ", p)
        return False
    print(f"ok   {label}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--java", default="http://localhost:8080")
    ap.add_argument("--py", default="http://localhost:8081")
    ap.add_argument("--mutate", action="store_true", help="POST identical new versions to both")
    args = ap.parse_args()

    failures = 0
    with httpx.Client(timeout=120) as c:
        def both(path):
            return c.get(args.java + path), c.get(args.py + path)

        def check(label, rj, rp, ignored=ALWAYS_IGNORED):
            nonlocal failures
            failures += 0 if compare(label, rj, rp, ignored) else 1

        files = c.get(f"{args.java}/api/files").json()
        check("/api/files", *both("/api/files"))
        for tmpl in FILE_ENDPOINTS:
            for f in files:
                path = tmpl.format(file=f["id"])
                check(path, *both(path))

        # change detail for every version that has a change event
        for f in files:
            for v in c.get(f"{args.java}/api/files/{f['id']}/versions").json():
                if v["changeEventId"]:
                    path = f"/api/versions/{v['versionId']}/change"
                    check(path, *both(path))

        if args.mutate:
            vj = c.get(f"{args.java}/api/files/{API_SPEC}/versions").json()
            vp = c.get(f"{args.py}/api/files/{API_SPEC}/versions").json()
            if diff(normalize(strip(vj, ALWAYS_IGNORED)), normalize(strip(vp, ALWAYS_IGNORED))):
                print(
                    f"\nRefusing to --mutate: API Specification has {len(vj)} versions in Java "
                    f"but {len(vp)} in Python, so the same edit would start from different content "
                    "and the comparison would be meaningless.\nReset both databases "
                    "(docker compose down -v && docker compose up -d, in both repos) and retry."
                )
                return 2
            print("\n--mutate: writing to BOTH databases")
            ignored = ALWAYS_IGNORED | MUTATION_IGNORED
            for name, content in MUTATIONS:
                body = {"content": content}
                rj = c.post(f"{args.java}/api/files/{API_SPEC}/versions", json=body)
                rp = c.post(f"{args.py}/api/files/{API_SPEC}/versions", json=body)
                check(f"POST versions [{name}]", rj, rp, ignored)
                if rj.status_code == 201 and rp.status_code == 201:
                    for label, resp in (("java", rj), ("py", rp)):
                        print(f"       {label}: v{resp.json()['versionNumber']} "
                              f"cosmetic={resp.json()['cosmetic']} "
                              f"impact rows={len(resp.json()['impact'])}")
                    cj, cp = rj.json()["versionId"], rp.json()["versionId"]
                    check(f"change detail [{name}]",
                          c.get(f"{args.java}/api/versions/{cj}/change"),
                          c.get(f"{args.py}/api/versions/{cp}/change"), ignored)
            vj = c.get(f"{args.java}/api/files/{API_SPEC}/versions")
            vp = c.get(f"{args.py}/api/files/{API_SPEC}/versions")
            check("versions list after mutation", vj, vp, ignored)

    if failures and not args.mutate:
        print("\nIf only /versions and /change checks failed, the two databases probably hold "
              "different version history (e.g. versions created earlier in only one stack).")
    print(f"\n{failures} failing check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
