# Discovery evaluation (synthetic corpus)

A 22-document corpus for a fictional payments platform, used to check that
candidate discovery can rediscover links that were deliberately hidden.

| | |
| --- | --- |
| `sample_corpus.sql` | 22 documents, current versions, and **14 visible** graph edges |
| `hidden_links.csv` | **12 held-out** true links. Never loaded into the graph |
| `corpus_files.csv` | document ids and names |
| `build_corpus.py` | regenerates the three files above (the source of truth) |
| `evaluate_discovery.py` | calls `GET /api/semantic-candidates/{id}/scores` and reports recall and precision against baselines |

Two documents (onboarding guide, marketing plan) are lexical distractors
with no real dependencies. Each document is short (about 70 words), so each
is a single chunk: this corpus does **not** exercise multi-chunk top-k
matching.

## Run it (PowerShell, repo root)

```powershell
# 1. load the corpus once (use ON_ERROR_STOP so a failure is loud)
Get-Content eval\sample_corpus.sql -Raw | docker compose exec -T postgres psql -U impact_radar -d impact_radar -v ON_ERROR_STOP=1

# 2. chunk + embed every document, then evaluate (needs Ollama running)
docker run --rm -v "${PWD}\eval:/eval" -w /eval python:3.12-slim `
  python evaluate_discovery.py --base-url http://host.docker.internal:8080 --index

# remove the corpus again
docker compose exec -T postgres psql -U impact_radar -d impact_radar -c "delete from files where id::text like '11000000%'"
```

The 8 original seed documents stay in the database. They are ignored by the
metrics (matched by file id, never by name) but still take part in the null
distribution and band cutoffs. Corpus document names must not collide with
the seed names; `build_corpus.py` asserts this.

If you loaded an earlier version of the corpus, run the delete command first
and then load again, otherwise the load fails on duplicate ids.

## What the report means

- **Recall@k**: share of the 12 hidden links found when each document's
  unlinked neighbours are ranked, counting a hit if either endpoint ranks
  the other in its top k.
- **Rankers**: `system` (corpus-relative confidence, tie-broken by raw
  semantic then TF-IDF), `semantic` (raw embedding similarity only),
  `tfidf` (raw TF-IDF cosine only), and the analytic `random` expectation.
- **Operating point**: the pairs discovery would actually persist (band
  above the corpus-derived floor), with precision and recall.

## Limits

- The corpus is **synthetic and written by the system's author**. It checks
  that the pipeline works end to end. It is not evidence of accuracy on real
  documents; use real corpora (Python PEPs, IETF RFCs) for that.
- Hidden links were authored to be recoverable from text (shared identifiers,
  explicit mentions, shared behaviour), which favours lexical methods.
- **Do not tune thresholds, alpha or weights on this data.** That would make
  any later result circular.
- Precision is a lower bound: only the 12 listed links count as true, so a
  surfaced pair that is genuinely related but unlisted counts as a miss.
- The `tfidf` baseline is TF-IDF cosine, not BM25.
