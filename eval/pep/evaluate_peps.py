#!/usr/bin/env python3
"""
PEP link-recovery evaluation. Protocol: PROTOCOL.md (fixed before any run).

For every document it calls  GET /api/semantic-candidates/{id}/scores  and ranks that
document's UNLINKED neighbours with four rankers:

    system    corpus-relative confidence (tie-break: raw semantic, then raw tf-idf)
    semantic  raw top-k chunk-pair embedding similarity only
    tfidf     raw TF-IDF cosine only (the system's own lexical statistic)
    bm25      independent BM25 computed here from the masked texts (k1=1.5, b=0.75)
    random    analytic expectation

A hidden link is FOUND at k if either endpoint ranks the other in its top k.
Reports recall@k with 95% bootstrap intervals and paired differences vs BM25,
MRR, the operating point (pairs discovery would persist) and per-type recall.

Run once per configuration and report whatever comes out. Do not tune on it.
Precision is a LOWER BOUND: only header links count as true.
"""
import argparse, csv, json, math, os, random, re, sys, time
import urllib.error, urllib.request
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
STOP = set("""the and for that with this from are was will has have not but all any can its into when which their they each
must should shall also than then use used uses using may per via such these those other about is be as of to in on or by an it
at if we you our one two""".split())


def http(method, url, timeout=300):
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8")
            return json.loads(body) if body.strip() else None
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url} -> HTTP {e.code}: {e.read().decode('utf-8','replace')[:300]}")
    except urllib.error.URLError as e:
        raise SystemExit(f"{method} {url} failed: {e.reason}")


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ BM25
def tokens(text):
    return [t for t in re.findall(r"[a-z0-9_]+", text.lower()) if len(t) > 2 and t not in STOP]


class BM25:
    def __init__(self, texts, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tf, self.len = {}, {}
        df = defaultdict(int)
        for i, t in texts.items():
            tf = defaultdict(int)
            for w in tokens(t):
                tf[w] += 1
            self.tf[i], self.len[i] = tf, sum(tf.values())
            for w in tf:
                df[w] += 1
        n = len(texts)
        self.avgdl = sum(self.len.values()) / n
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}
        self.post = defaultdict(list)
        for i, tf in self.tf.items():
            for w, c in tf.items():
                self.post[w].append((i, c))

    def scores(self, query_id, pool):
        pool = set(pool)
        out = defaultdict(float)
        for w in self.tf[query_id]:
            idf = self.idf[w]
            for d, c in self.post[w]:
                if d in pool:
                    out[d] += idf * c * (self.k1 + 1) / (c + self.k1 * (1 - self.b + self.b * self.len[d] / self.avgdl))
        return out


# ------------------------------------------------------------------ stats
def pct(vals, q):
    vals = sorted(vals)
    return vals[min(len(vals) - 1, max(0, int(q * (len(vals) - 1) + 0.5)))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default=os.environ.get("IMPACT_RADAR_URL", "http://localhost:8080"))
    ap.add_argument("--hidden", default=os.path.join(HERE, "hidden_h100.csv"))
    ap.add_argument("--label", default="")
    ap.add_argument("--index", action="store_true", help="POST /api/embeddings/{id} for every document first")
    ap.add_argument("--ks", default="1,5,10,20,50")
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--boot-seed", type=int, default=20261013)
    ap.add_argument("--limit", type=int, default=0, help="(testing only) evaluate only the first N documents")
    ap.add_argument("--out")
    a = ap.parse_args()
    ks = [int(k) for k in a.ks.split(",")]
    base = a.base_url.rstrip("/")

    docs = read_csv(os.path.join(HERE, "docs.csv"))
    ids = [d["id"] for d in docs]
    idset = set(ids)
    name_of = {d["id"]: d["name"] for d in docs}
    pep_of = {d["id"]: d["pep"] for d in docs}
    texts = {}
    with open(os.path.join(HERE, "texts.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            texts[r["id"]] = r["text"]
    hidden = {}
    for r in read_csv(a.hidden):
        hidden[frozenset((r["source_id"], r["target_id"]))] = r
    print(f"config {a.label or os.path.basename(a.hidden)}: {len(ids)} documents, {len(hidden)} hidden links", flush=True)

    if a.index:
        t0 = time.time()
        for n, i in enumerate(ids, 1):
            http("POST", f"{base}/api/embeddings/{i}")
            if n % 50 == 0:
                print(f"  indexed {n}/{len(ids)}  ({time.time() - t0:.0f}s)", file=sys.stderr, flush=True)

    bm25 = BM25(texts)
    rankers = ["system", "semantic", "tfidf", "bm25"]
    ranks = defaultdict(dict)        # (src, tgt) -> ranker -> rank
    poolsize = {}                    # src -> pool size
    suggested = {r: {k: set() for k in ks} for r in rankers}
    surfaced = {}                    # frozenset -> best entry
    cfg = None
    sources = ids[: a.limit] if a.limit else ids

    t0 = time.time()
    for n, src in enumerate(sources, 1):
        rep = http("GET", f"{base}/api/semantic-candidates/{src}/scores")
        cfg = (rep["corpusSize"], rep["nullSampleSize"], rep["reviewFloor"], rep["highEvidenceCutoff"])
        pool = [e for e in rep["neighbours"]
                if e["fileId"] in idset and e["fileId"] != src and not e["alreadyLinkedOrVetoed"]]
        poolsize[src] = len(pool)
        sem = lambda e: e["rawValues"].get("semantic", 0.0)
        lex = lambda e: e["rawValues"].get("lexical", 0.0)
        bm = bm25.scores(src, [e["fileId"] for e in pool])
        keys = {
            "system": lambda e: (e["confidence"], sem(e), lex(e)),
            "semantic": lambda e: (sem(e),),
            "tfidf": lambda e: (lex(e),),
            "bm25": lambda e: (bm.get(e["fileId"], 0.0), sem(e)),
        }
        for r in rankers:
            ordered = sorted(pool, key=keys[r], reverse=True)
            for i, e in enumerate(ordered, 1):
                if frozenset((src, e["fileId"])) in hidden:
                    ranks[(src, e["fileId"])][r] = i
            for k in ks:
                for e in ordered[:k]:
                    suggested[r][k].add(frozenset((src, e["fileId"])))
        for e in pool:
            if e["band"] != "BELOW_FLOOR":
                key = frozenset((src, e["fileId"]))
                if key not in surfaced or e["confidence"] > surfaced[key]["confidence"]:
                    surfaced[key] = {**e, "source": src}
        if n % 50 == 0:
            print(f"  scored {n}/{len(sources)}  ({time.time() - t0:.0f}s)", file=sys.stderr, flush=True)

    if a.limit:   # restrict links to evaluated sources when smoke-testing
        scored = set(sources)
        hidden = {p: r for p, r in hidden.items() if any(x in scored for x in p)}
    links = list(hidden)
    print(f"corpus {cfg[0]}  null sample {cfg[1]} pairs  review floor {cfg[2]:.3f}  high cutoff {cfg[3]:.3f}\n")

    def best(p, r):
        x, y = tuple(p)
        v = [ranks[(x, y)].get(r), ranks[(y, x)].get(r)]
        v = [t for t in v if t]
        return min(v) if v else None

    def rand_found(p, k):
        x, y = tuple(p)
        q = 1.0
        for s in (x, y):
            n = poolsize.get(s, 0)
            if n:
                q *= 1 - min(k, n) / n
        return 1 - q

    best_rank = {r: [best(p, r) for p in links] for r in rankers}
    found = lambda r, k, idx: sum(1 for i in idx if (best_rank[r][i] or 10**9) <= k) / len(idx)
    all_idx = list(range(len(links)))

    rng = random.Random(a.boot_seed)
    boots = [[rng.randrange(len(links)) for _ in links] for _ in range(a.boot)]

    results = {"config": a.label, "links": len(links), "recall": {}, "recall_ci": {}, "diff_vs_bm25_ci": {}, "mrr": {}}
    print(f"RECALL@k  (hidden links found / {len(links)}; 95% bootstrap interval in brackets)")
    print(f"{'ranker':<10}" + "".join(f"{'k=' + str(k):>20}" for k in ks))
    for r in rankers:
        cells = []
        results["recall"][r], results["recall_ci"][r] = {}, {}
        for k in ks:
            v = found(r, k, all_idx)
            ci = sorted(found(r, k, b) for b in boots)
            lo, hi = pct(ci, 0.025), pct(ci, 0.975)
            results["recall"][r][k] = v
            results["recall_ci"][r][k] = [lo, hi]
            cells.append(f"{v:.2f} [{lo:.2f},{hi:.2f}]")
        print(f"{r:<10}" + "".join(f"{c:>20}" for c in cells))
    cells = []
    results["recall"]["random"] = {}
    for k in ks:
        v = sum(rand_found(p, k) for p in links) / len(links)
        results["recall"]["random"][k] = v
        cells.append(f"{v:.2f}")
    print(f"{'random':<10}" + "".join(f"{c:>20}" for c in cells))

    print("\nPAIRED DIFFERENCE IN RECALL vs BM25 (same resamples; interval excluding 0 = distinguishable)")
    print(f"{'ranker':<10}" + "".join(f"{'k=' + str(k):>22}" for k in ks))
    for r in ("system", "semantic", "tfidf"):
        cells = []
        results["diff_vs_bm25_ci"][r] = {}
        for k in ks:
            d = found(r, k, all_idx) - found("bm25", k, all_idx)
            ci = sorted(found(r, k, b) - found("bm25", k, b) for b in boots)
            lo, hi = pct(ci, 0.025), pct(ci, 0.975)
            results["diff_vs_bm25_ci"][r][k] = [d, lo, hi]
            cells.append(f"{d:+.2f} [{lo:+.2f},{hi:+.2f}]")
        print(f"{r:<10}" + "".join(f"{c:>22}" for c in cells))

    print("\nMRR of the best rank, and median best rank")
    for r in rankers:
        rr = [b for b in best_rank[r]]
        mrr = sum(1 / b for b in rr if b) / len(rr)
        med = sorted(b if b else 10**9 for b in rr)[len(rr) // 2]
        results["mrr"][r] = mrr
        print(f"  {r:<10} MRR {mrr:.3f}   median rank {med}")

    print("\nPRECISION@k of the union of each document's top-k suggestions (lower bound)")
    print(f"{'ranker':<10}" + "".join(f"{'k=' + str(k):>9}" for k in ks))
    for r in rankers:
        row = []
        for k in ks:
            s = suggested[r][k]
            row.append(sum(1 for p in s if p in hidden) / len(s) if s else 0.0)
        print(f"{r:<10}" + "".join(f"{v:>9.3f}" for v in row))

    hits = [p for p in surfaced if p in hidden]
    print("\nOPERATING POINT (pairs discovery would persist: band above the corpus-derived floor)")
    print(f"  surfaced pairs {len(surfaced)}   header-labelled true {len(hits)}   "
          f"precision (lower bound) {len(hits) / len(surfaced):.3f}" if surfaced else "  surfaced pairs 0")
    print(f"  recall at operating point {len(hits)}/{len(links)} = {len(hits) / len(links):.2f}")
    results["operating_point"] = {"surfaced": len(surfaced), "true": len(hits), "links": len(links)}

    print("\nRECALL@10 BY LINK TYPE (system / bm25)")
    for typ in ("depends_on", "supersedes"):
        idx = [i for i, p in enumerate(links) if hidden[p]["relationship_type"] == typ]
        if idx:
            print(f"  {typ:<11} n={len(idx):<3} {found('system', 10, idx):.2f} / {found('bm25', 10, idx):.2f}")

    print("\nHIGHEST-CONFIDENCE SURFACED PAIRS NOT LABELLED TRUE (inspect: wrong, or related but unlabelled)")
    for p, e in sorted(((p, e) for p, e in surfaced.items() if p not in hidden), key=lambda x: -x[1]["confidence"])[:12]:
        x, y = tuple(p)
        print(f"  {e['confidence']:.2f} {e['band']:<13} PEP {pep_of[x]} {name_of[x][:34]!r}  <->  PEP {pep_of[y]} {name_of[y][:34]!r}")

    if a.out:
        json.dump(results, open(a.out, "w"), indent=2, default=str)
        print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
