-- V12: Unsupervised confidence + diff-aware severity
--
-- Candidates keep per-signal contributions and the chunk pairs that
-- support them, so confidence is explainable and nothing is a black box.
-- Impact predictions keep reach and severity separately:
--     impact_score = reach_score * severity

BEGIN;

ALTER TABLE relationship_candidates
    ADD COLUMN IF NOT EXISTS signal_contributions JSONB,
    ADD COLUMN IF NOT EXISTS supporting_chunks JSONB,
    ADD COLUMN IF NOT EXISTS review_band TEXT
        CHECK (review_band IN ('REVIEW', 'HIGH_EVIDENCE')),
    ADD COLUMN IF NOT EXISTS null_sample_size INTEGER;

COMMENT ON COLUMN relationship_candidates.confidence IS
    'Corpus-relative evidence strength (noisy-OR over independent evidence '
    'families). NOT a calibrated probability.';

COMMENT ON COLUMN relationship_candidates.signal_contributions IS
    'Per-signal evidence values in [0,1]: semantic, lexical, mention, reciprocal.';

COMMENT ON COLUMN relationship_candidates.supporting_chunks IS
    'Top-k chunk pairs [{sourceChunk,targetChunk,similarity}] behind the semantic signal.';

COMMENT ON COLUMN relationship_candidates.null_sample_size IS
    'Random cross-document pairs used to build this corpus null distribution.';

ALTER TABLE impact_predictions
    ADD COLUMN IF NOT EXISTS reach_score NUMERIC(8,6),
    ADD COLUMN IF NOT EXISTS severity NUMERIC(5,4),
    ADD COLUMN IF NOT EXISTS severity_rationale TEXT;

COMMENT ON COLUMN impact_predictions.reach_score IS
    'Graph reach: confidence x weight x hop decay along the best path.';

COMMENT ON COLUMN impact_predictions.severity IS
    'Diff-aware severity of this change for this dependent, in [0,1].';

COMMIT;
