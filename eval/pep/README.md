# PEP link-recovery evaluation

Real data, real labels, an independent baseline. Read `PROTOCOL.md` first: it
fixes what is measured and how, and was written before any real run.

| File | |
| --- | --- |
| `PROTOCOL.md` | the protocol, including disclosure of system changes |
| `build_pep_corpus.py` | rebuilds the corpus from a `python/peps` checkout |
| `evaluate_peps.py` | runs the evaluation against the live app |
| `docs.csv`, `hidden_h100.csv`, `hidden_h20.csv`, `edges_h20.sql`, `corpus_stats.json` | generated data (small, committed) |
| `corpus.sql`, `texts.jsonl` | generated corpus (about 6 MB, git-ignored; regenerate with the builder) |

## Run (PowerShell, repo root; Ollama running; backend rebuilt)

```powershell
# 1. load the 740 documents (copy the file in: piping 3 MB through PowerShell mangles encodings)
docker compose cp eval\pep\corpus.sql postgres:/tmp/pep_corpus.sql
docker compose exec -T postgres psql -U impact_radar -d impact_radar -v ON_ERROR_STOP=1 -f /tmp/pep_corpus.sql

# 2. configuration B (primary): chunk + embed everything, then evaluate. Slow: about 5,500 embedding calls.
docker run --rm -v "${PWD}\eval\pep:/pep" -w /pep python:3.12-slim `
  python evaluate_peps.py --base-url http://host.docker.internal:8080 --index --label B-all-hidden --hidden hidden_h100.csv --out results_B.json

# 3. configuration A (secondary): load the 68 visible links, evaluate the 18 hidden ones (no --index needed)
docker compose cp eval\pep\edges_h20.sql postgres:/tmp/pep_edges.sql
docker compose exec -T postgres psql -U impact_radar -d impact_radar -v ON_ERROR_STOP=1 -f /tmp/pep_edges.sql
docker run --rm -v "${PWD}\eval\pep:/pep" -w /pep python:3.12-slim `
  python evaluate_peps.py --base-url http://host.docker.internal:8080 --label A-20pct-hidden --hidden hidden_h20.csv --out results_A.json

# clean up
docker compose exec -T postgres psql -U impact_radar -d impact_radar -c "delete from files where id::text like '12000000%'"
```

The first `/scores` call builds the corpus profile (loads about 5,500 chunk
vectors and samples the null distributions) and can take a minute or two;
later calls reuse it. If the backend runs out of memory, give it more heap
(`JAVA_TOOL_OPTIONS=-Xmx1g`).

To regenerate the data: `git clone --depth 1 https://github.com/python/peps`, check out
the pinned commit in `PROTOCOL.md`, then
`python build_pep_corpus.py --peps-dir <clone>/peps --commit <sha>`.
