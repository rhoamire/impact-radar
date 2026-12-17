#!/usr/bin/env python3
"""
Hidden-link recovery evaluation for Impact Radar candidate discovery.

For every document in corpus_files.csv it calls
    GET /api/semantic-candidates/{id}/scores
and checks where the HIDDEN links (hidden_links.csv, never loaded into
the graph) land when each document's unlinked neighbours are ranked by:

    system    corpus-relative confidence (tie-break: raw semantic, raw tf-idf)
    semantic  raw top-k chunk-pair embedding similarity only
    tfidf     raw TF-IDF cosine only
    random    analytic expectation for a random ordering

A hidden pair counts as found at k if either endpoint ranks the other in
its top k (discovery is run per file, so either direction is a hit).

LIMITS, stated honestly:
  * The corpus is synthetic and written by the system's author. This is a
    pipeline check, not evidence of accuracy on real documents.
  * Never tune thresholds on this data; that would make it circular.
  * Precision is a LOWER BOUND: only the 12 listed links count as true, and
    a surfaced pair that is genuinely related but unlisted counts as wrong.
  * The tfidf baseline is TF-IDF cosine, not BM25.
"""
import argparse
import csv
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def http(method, url, timeout=120):
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body.strip() else None
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"{method} {url} -> HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        raise SystemExit(f"{method} {url} failed: {e.reason}")


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rankers():
    sem = lambda e: e["rawValues"].get("semantic", 0.0)
    lex = lambda e: e["rawValues"].get("lexical", 0.0)
    return {
        "system": lambda e: (e["confidence"], sem(e), lex(e)),
        "semantic": lambda e: (sem(e),),
        "tfidf": lambda e: (lex(e),),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default=os.environ.get("IMPACT_RADAR_URL", "http://localhost:8080"))
    ap.add_argument("--index", action="store_true", help="POST /api/embeddings/{id} for every document first")
    ap.add_argument("--ks", default="1,3,5", help="comma separated k values")
    ap.add_argument("--out", help="write full results as JSON to this path")
    args = ap.parse_args()
    ks = [int(k) for k in args.ks.split(",")]
    base = args.base_url.rstrip("/")

    files = read_csv(os.path.join(HERE, "corpus_files.csv"))
    id_of = {f["name"]: f["id"] for f in files}
    if len(id_of) != len(files):
        raise SystemExit("corpus_files.csv has duplicate document names")
    name_of = {f["id"]: f["name"] for f in files}
    ids = set(name_of)
    hidden_rows = read_csv(os.path.join(HERE, "hidden_links.csv"))
    hidden = {}          # frozenset({id, id}) -> csv row
    for r in hidden_rows:
        hidden[frozenset((id_of[r["source"]], id_of[r["target"]]))] = r

    if args.index:
        for f in files:
            http("POST", f"{base}/api/embeddings/{f['id']}")
        print(f"indexed {len(files)} documents")

    reports = {}         # source id -> report
    for f in files:
        reports[f["id"]] = http("GET", f"{base}/api/semantic-candidates/{f['id']}/scores")

    any_report = next(iter(reports.values()))
    print(f"corpus size {any_report['corpusSize']}  null sample {any_report['nullSampleSize']} pairs  "
          f"review floor {any_report['reviewFloor']:.3f}  high cutoff {any_report['highEvidenceCutoff']:.3f}")
    print(f"documents evaluated {len(ids)}   hidden links {len(hidden)}")
    # Documents outside the corpus (e.g. the original seed data) are ignored by
    # id, even when they share a name with a corpus document.
    foreign = {e["fileId"] for rep in reports.values() for e in rep["neighbours"] if e["fileId"] not in ids}
    print(f"other documents in the database, ignored by the metrics: {len(foreign)}\n")

    # candidates per source: unlinked, in the evaluation set (matched by id)
    cands = {}
    for src, rep in reports.items():
        cands[src] = [e for e in rep["neighbours"]
                      if e["fileId"] in ids and e["fileId"] != src and not e["alreadyLinkedOrVetoed"]]

    rk = rankers()
    ranked = {r: {} for r in rk}          # ranker -> src -> ordered list
    rank_of = {r: {} for r in rk}         # ranker -> (src,tgt) -> 1-based rank
    for r, key in rk.items():
        for src, lst in cands.items():
            ordered = sorted(lst, key=key, reverse=True)
            ranked[r][src] = ordered
            for i, e in enumerate(ordered, 1):
                rank_of[r][(src, e["fileId"])] = i

    def best_rank(r, pair):
        a, b = tuple(pair)
        ranks = [rank_of[r].get((a, b)), rank_of[r].get((b, a))]
        ranks = [x for x in ranks if x is not None]
        return min(ranks) if ranks else None

    def random_found(pair, k):
        a, b = tuple(pair)
        p = 1.0
        for s in (a, b):
            n = len(cands[s])
            if n:
                p *= 1.0 - min(k, n) / n
        return 1.0 - p

    results = {"recall": {}, "precision": {}}
    print("RECALL@k  (hidden links found / %d)" % len(hidden))
    print(f"{'ranker':<10}" + "".join(f"{'k=' + str(k):>8}" for k in ks))
    for r in list(rk) + ["random"]:
        row = []
        for k in ks:
            if r == "random":
                v = sum(random_found(p, k) for p in hidden) / len(hidden)
            else:
                v = sum(1 for p in hidden if (best_rank(r, p) or 10**9) <= k) / len(hidden)
            row.append(v)
        results["recall"][r] = dict(zip(ks, row))
        print(f"{r:<10}" + "".join(f"{v:>8.2f}" for v in row))

    print("\nPRECISION@k of the union of each document's top-k suggestions (lower bound)")
    print(f"{'ranker':<10}" + "".join(f"{'k=' + str(k):>8}" for k in ks))
    for r in rk:
        row = []
        for k in ks:
            suggested = set()
            for src, lst in ranked[r].items():
                for e in lst[:k]:
                    suggested.add(frozenset((src, e["fileId"])))
            hit = sum(1 for p in suggested if p in hidden)
            row.append(hit / len(suggested) if suggested else 0.0)
        results["precision"][r] = dict(zip(ks, row))
        print(f"{r:<10}" + "".join(f"{v:>8.2f}" for v in row))

    # operating point: what discovery actually persists (band above floor)
    surfaced = {}
    for src, lst in cands.items():
        for e in lst:
            if e["band"] != "BELOW_FLOOR":
                key = frozenset((src, e["fileId"]))
                if key not in surfaced or e["confidence"] > surfaced[key]["confidence"]:
                    surfaced[key] = {**e, "source": src}
    hits = [p for p in surfaced if p in hidden]
    print("\nOPERATING POINT (pairs discovery would persist: band above the corpus-derived floor)")
    print(f"  surfaced pairs: {len(surfaced)}   true hidden among them: {len(hits)}   "
          f"precision (lower bound): {len(hits) / len(surfaced):.2f}" if surfaced else "  surfaced pairs: 0")
    print(f"  recall at operating point: {len(hits)}/{len(hidden)} = {len(hits) / len(hidden):.2f}")
    results["operating_point"] = {"surfaced": len(surfaced), "true_hidden_surfaced": len(hits),
                                  "hidden_total": len(hidden)}

    print("\nPER HIDDEN LINK  (best rank over both directions; '-' = not ranked)")
    print(f"{'link':<62}{'sys':>5}{'sem':>5}{'tfidf':>6}  band / confidence")
    for p, row in hidden.items():
        a, b = id_of[row["source"]], id_of[row["target"]]
        rs = [best_rank(r, p) for r in ("system", "semantic", "tfidf")]
        # band of the direction that ranks best under the system
        cand = [(rank_of["system"].get((x, y)), x, y) for x, y in ((a, b), (b, a))
                if rank_of["system"].get((x, y))]
        info = ""
        if cand:
            _, x, y = min(cand)
            e = next(e for e in cands[x] if e["fileId"] == y)
            sigs = " ".join(f"{k[:3]}={v:.2f}" for k, v in e["signals"].items() if v > 0)
            info = f"{e['band']} {e['confidence']:.2f}  {sigs}"
        label = f"{row['source']} -> {row['target']}"
        print(f"{label[:61]:<62}" + "".join(f"{(str(x) if x else '-'):>{w}}" for x, w in zip(rs, (5, 5, 6))) + f"  {info}")
    print("  author hints (how each link is expressed in the text) are in hidden_links.csv")

    fps = [(p, e) for p, e in surfaced.items() if p not in hidden]
    if fps:
        print("\nSURFACED BUT NOT LISTED AS A TRUE LINK (inspect: may be wrong, or genuinely related but unlisted)")
        for p, e in sorted(fps, key=lambda x: -x[1]["confidence"]):
            a, b = tuple(p)
            print(f"  {e['confidence']:.2f} {e['band']:<14}{name_of[a]}  <->  {name_of[b]}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, default=str)
        print(f"\nwrote {args.out}")


if __name__ == "__main__":
    sys.exit(main())
