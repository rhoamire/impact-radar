#!/usr/bin/env python3
"""
Builds the PEP link-recovery corpus from a checkout of github.com/python/peps.

    python build_pep_corpus.py --peps-dir /path/to/peps/peps --commit <sha>

Ground truth (header links only; see PROTOCOL.md):
    Requires: A requires B        -> A depends_on B
    Replaces: A replaces B        -> A supersedes B
    Superseded-By: A by B         -> B supersedes A
Duplicates are collapsed to unordered pairs.

Leakage control: the header block is dropped entirely, and every explicit
reference to another PEP is masked, so a link can only be recovered from
prose.

Outputs (next to this file):
    corpus.sql          files + current versions only (NO relationships)
    edges_h20.sql       the 80% of links that stay VISIBLE in configuration A
    hidden_h100.csv     configuration B: all links hidden (primary)
    hidden_h20.csv      configuration A: 20% of links hidden
    docs.csv            id,pep,name,body_chars
    texts.jsonl         id,text (the masked, truncated body; used for the BM25 baseline)
    corpus_stats.json   counts and masking statistics
"""
import argparse
import csv
import glob
import json
import math
import os
import random
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- fixed before any result existed; do not change after seeing results ----
MAX_BODY_CHARS = 4000
MIN_BODY_CHARS = 800
SEED = 20261013
HIDDEN_FRACTION_A = 0.20

SEED_NAMES = {"API Specification", "Authentication Design", "Payment Service Design",
              "Checkout Service Design", "Mobile Client Specification", "Database Schema",
              "QA Test Plan", "Deployment Runbook"}

HDR = re.compile(r"^([A-Za-z-]+):\s*(.*)$")

# order matters: URLs first, then roles, then bare references
MASKS = [
    ("url", re.compile(r"https?://\S*pep\S*", re.I)),
    ("role", re.compile(r":pep:`[^`]*`")),
    ("pepN", re.compile(r"\bPEPs?[ -]?\d+\b", re.I)),
    ("pep-NNNN", re.compile(r"\bpep-\d{3,4}\b", re.I)),
]


def fid(n): return f"12000000-0000-0000-0000-{n:012d}"
def vid(n): return f"22000000-0000-0000-0000-{n:012d}"
def rid(k): return f"32000000-0000-0000-0000-{k:012d}"


def ascii_fold(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def parse(text):
    head, _, body = text.partition("\n\n")
    h, last = {}, None
    for line in head.split("\n"):
        if line[:1] in (" ", "\t") and last:
            h[last] += " " + line.strip()
            continue
        m = HDR.match(line)
        if m:
            last = m.group(1)
            h[last] = m.group(2).strip()
    return h, body


def mask(body, counts):
    for name, rx in MASKS:
        body, n = rx.subn("PEP" if name != "url" else "", body)
        counts[name] = counts.get(name, 0) + n
    return body


def truncate(s, limit):
    if len(s) <= limit:
        return s
    cut = s.rfind("\n", 0, limit)
    if cut < limit * 0.6:
        cut = s.rfind(" ", 0, limit)
    return s[: max(cut, 1)].rstrip()


def q(text):
    assert "$doc$" not in text
    return "$doc$" + text + "$doc$"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--peps-dir", required=True, help="the 'peps' directory of a python/peps checkout")
    ap.add_argument("--commit", required=True, help="python/peps commit sha (recorded in stats)")
    args = ap.parse_args()

    docs, raw_edges, mask_counts = {}, [], {}
    for f in sorted(glob.glob(os.path.join(args.peps_dir, "pep-*.rst"))):
        text = open(f, encoding="utf-8").read()
        h, body = parse(text)
        if "PEP" not in h or "Title" not in h:
            continue
        n = int(h["PEP"])
        for key in ("Requires", "Replaces", "Superseded-By"):
            for x in re.findall(r"\d+", h.get(key, "")):
                raw_edges.append((key, n, int(x)))
        body = mask(body, mask_counts)
        body = ascii_fold(body)
        body = re.sub(r"\n{3,}", "\n\n", body).strip()
        body = truncate(body, MAX_BODY_CHARS)
        if len(body) < MIN_BODY_CHARS:
            continue
        docs[n] = {"title": mask(ascii_fold(h["Title"]), mask_counts).strip(), "type": ascii_fold(h.get("Type", "")), "body": body}

    # unique names; never collide with the original seed data
    used = set(SEED_NAMES)
    for n in sorted(docs):
        name = docs[n]["title"]
        if name in used:
            name = f"{name} [PEP {n}]"
        assert name not in used, name
        used.add(name)
        docs[n]["name"] = name

    # edges: both endpoints in the corpus, collapse to unordered pairs
    pairs = {}
    for key, a, b in sorted(raw_edges):
        if a == b or a not in docs or b not in docs:
            continue
        src, tgt, typ = (a, b, "depends_on") if key == "Requires" else \
                        (a, b, "supersedes") if key == "Replaces" else (b, a, "supersedes")
        pairs.setdefault(frozenset((a, b)), (src, tgt, typ, key))
    edges = [pairs[k] for k in sorted(pairs, key=lambda s: tuple(sorted(s)))]

    rng = random.Random(SEED)
    k_hidden = max(1, math.ceil(HIDDEN_FRACTION_A * len(edges)))
    hidden_idx = set(rng.sample(range(len(edges)), k_hidden))
    hidden_a = [e for i, e in enumerate(edges) if i in hidden_idx]
    visible_a = [e for i, e in enumerate(edges) if i not in hidden_idx]

    # --- outputs
    ns = sorted(docs)
    with open(os.path.join(HERE, "corpus.sql"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"-- Generated by build_pep_corpus.py from python/peps @ {args.commit}\n")
        f.write("-- Documents only; relationships are loaded separately (see README).\nBEGIN;\n")
        f.write("INSERT INTO files (id, name, description, document_type) VALUES\n")
        f.write(",\n".join(f"('{fid(n)}', {q(docs[n]['name'])}, {q(docs[n]['type'] or 'pep')}, {q('pep')})" for n in ns) + ";\n")
        f.write("INSERT INTO file_versions (id, file_id, version_number, content, content_hash, is_current) VALUES\n")
        f.write(",\n".join(f"('{vid(n)}', '{fid(n)}', 1, {q(docs[n]['body'])}, 'sha-pep-{n}', TRUE)" for n in ns) + ";\nCOMMIT;\n")

    with open(os.path.join(HERE, "edges_h20.sql"), "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Configuration A: the 80% of links that stay visible (excluded from discovery).\nBEGIN;\n")
        if visible_a:
            f.write("INSERT INTO file_relationships (id, source_file_id, target_file_id, relationship_type, confidence, evidence) VALUES\n")
            f.write(",\n".join(f"('{rid(i + 1)}', '{fid(s)}', '{fid(t)}', '{typ}', 1.0, {q('PEP header: ' + key)})"
                               for i, (s, t, typ, key) in enumerate(visible_a)) + ";\n")
        f.write("COMMIT;\n")

    def write_hidden(path, rows):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["source_id", "target_id", "source_pep", "target_pep", "relationship_type", "header"])
            for s, t, typ, key in rows:
                w.writerow([fid(s), fid(t), s, t, typ, key])

    write_hidden(os.path.join(HERE, "hidden_h100.csv"), edges)
    write_hidden(os.path.join(HERE, "hidden_h20.csv"), hidden_a)

    with open(os.path.join(HERE, "docs.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "pep", "name", "body_chars"])
        for n in ns:
            w.writerow([fid(n), n, docs[n]["name"], len(docs[n]["body"])])

    with open(os.path.join(HERE, "texts.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for n in ns:
            f.write(json.dumps({"id": fid(n), "text": docs[n]["body"]}) + "\n")

    stats = {
        "source": "https://github.com/python/peps", "commit": args.commit,
        "seed": SEED, "max_body_chars": MAX_BODY_CHARS, "min_body_chars": MIN_BODY_CHARS,
        "documents": len(docs), "undirected_links": len(edges),
        "links_by_type": {t: sum(1 for e in edges if e[2] == t) for t in ("depends_on", "supersedes")},
        "config_A_hidden": len(hidden_a), "config_A_visible": len(visible_a),
        "references_masked": mask_counts,
    }
    json.dump(stats, open(os.path.join(HERE, "corpus_stats.json"), "w"), indent=2)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
