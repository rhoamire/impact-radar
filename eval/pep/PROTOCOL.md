# PEP link-recovery evaluation: protocol

Written and committed **before any run with real embeddings**. Nothing below
may be changed after a real result has been seen. If something must change,
add a dated note at the bottom and report both versions.

## Question

Given only the text of Python Enhancement Proposals, can candidate discovery
rediscover links that authors recorded in the PEP headers, and how does it
compare with plain BM25?

## Data

- Source: https://github.com/python/peps, commit `193d435ad52b993d7ab2b133d543dd6b78fbcfbd`.
- 744 PEP files with a parsable header; 740 remain after dropping bodies
  shorter than 800 characters.
- Embedding model: `all-minilm` via Ollama (as configured in the app). Fixed.

## Ground truth

Header links only, between documents that are both in the corpus:

| Header | Meaning | Mapped type |
| --- | --- | --- |
| `Requires: B` on A | A requires B | `depends_on` |
| `Replaces: B` on A | A replaces B | `supersedes` |
| `Superseded-By: B` on A | B supersedes A | `supersedes` |

Collapsed to **86 unordered pairs** (39 `depends_on`, 47 `supersedes`).
Relationship type is *not* predicted or scored; discovery ranks pairs, and
types are reported only for breakdown.

## Leakage control

The system sees text only. The header block is dropped. Every explicit
reference to another PEP is masked: `:pep:` roles (3,628), `PEP N` / `PEP-N`
(767), `pep-NNNN` and PEP URLs (301). Titles are used as document names with
PEP numbers masked. Text is ASCII-folded. Each body is truncated to its first
4,000 characters (abstract and motivation), about 7.4 chunks per document.

## Configurations (both reported; B is primary)

Chosen from the link count alone, before results: hiding only 20% of 86 links
leaves too few to say anything.

- **B (primary):** all 86 links hidden, no relationships loaded.
- **A (secondary):** 18 links hidden (20%, seed `20261013`), the other 68
  loaded as visible relationships, so they are excluded from discovery.

## System under test

The graph is not an input to scoring. Visible links only remove pairs from the
candidate pool. Rankers, per source document, over its unlinked neighbours:

- `system`: corpus-relative confidence, ties broken by raw semantic then raw TF-IDF
- `semantic`: raw top-3 chunk-pair embedding similarity only
- `tfidf`: the system's own TF-IDF cosine only
- `bm25`: independent implementation in the evaluator (k1 = 1.5, b = 0.75,
  stop words removed, query = every distinct term of the source document)
- `random`: analytic expectation

## Metrics

A hidden link is **found at k** if either endpoint ranks the other in its top k.

- recall@k for k in 1, 5, 10, 20, 50, with 95% bootstrap intervals
  (1,000 resamples over links, seed `20261013`)
- paired difference vs BM25 on the same resamples
- MRR of the best rank, and the median best rank
- precision@k of the union of suggestions: a **lower bound** only
- operating point: pairs the system would persist (band above the
  corpus-derived floor), how many are header-labelled true, recall of the
  links among them, and surfaced pairs per document
- recall@10 by link type

## What will be reported

The first complete run of each configuration, as is, with every table the
evaluator prints. No reruns except for infrastructure failure (documented).
No tuning of any threshold, budget, k or weight on this data.

## Known limits (stated in advance)

- Only 86 labelled links among about 273,000 possible pairs. Many truly
  related PEPs are unlabelled, so precision is a lower bound and can look
  tiny for a system that behaves well.
- With 86 links the intervals are wide. Differences smaller than the
  interval are not claims.
- `Replaces` and `Superseded-By` links often come with restated content, which
  may favour lexical methods.
- One corpus, one writing style, one embedding model, first 4,000 characters.
- PEP-number masking removes explicit references, but not prose such as
  "the previous proposal on type hints".

## System changes made before the first real run (full disclosure)

All were made while building this evaluation, using synthetic data and a
stand-in embedding (hashed bag of words) on the real texts, never real
embedding results. They are recorded so nothing is hidden.

1. Empirical p-values count ties as at least as extreme (`P(null >= x)`), found
   via the synthetic payments corpus: neighbour ranks are discrete and the old
   strict inequality made common values look rare.
2. Title mentions match whole words and need at least two words (full title and
   shortened title alike), found via the same corpus.
3. Review band: a per-document false-alert budget (1 spurious candidate per
   document for the floor, 0.1 for HIGH_EVIDENCE) instead of a fixed pair-level
   rate, which grows with N^2. Found on the stand-in run (20,602 pairs surfaced
   of about 273,000). Related changes: the null sample cap rose from 200 to
   3,000 pairs; the sample is split so pairs that set the band are not scored
   against a null containing themselves; the band is defined on the uncapped
   noisy-OR evidence because capped confidence ties at the cap. Spurious
   candidates per document are now about 1 at 20, 60 and 120 documents
   (previously 1.1, 1.8, 3.7).
4. The corpus profile is cached until the indexed content changes (performance only).
