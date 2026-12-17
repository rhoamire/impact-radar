"""Port of CorpusProfileTest.java."""

import math
import random
from uuid import uuid4

from app.scoring.corpus_profile import (
    CONFIDENCE_CAP,
    LEXICAL,
    MENTION,
    RECIPROCAL,
    SEMANTIC,
    Band,
    Chunk,
    CorpusDoc,
    CorpusProfile,
    combine,
    noisy_or,
)


def _doc(name: str, content: str, embedding: list[float]) -> CorpusDoc:
    return CorpusDoc(
        file_id=uuid4(),
        name=name,
        content=content,
        chunks=[Chunk(index=0, text=content, embedding=embedding)],
    )


def _words(rng: random.Random, vocab: list[str], count: int) -> str:
    return " ".join(rng.choice(vocab) for _ in range(count))


def _random_unit(rng: random.Random, dim: int) -> list[float]:
    v = [rng.gauss(0.0, 1.0) for _ in range(dim)]
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v]


def _perturb(rng: random.Random, base: list[float], noise: float) -> list[float]:
    return [x + noise * rng.gauss(0.0, 1.0) for x in base]


def _synthetic_corpus(noise_docs: int, seed: int) -> list[CorpusDoc]:
    rng = random.Random(seed)
    vocab = [f"term{i}" for i in range(300)]
    base = _random_unit(rng, 32)
    shared = _words(rng, vocab, 25)
    docs = [
        _doc(
            "Alpha Design",
            f"Alpha design covers {shared} {_words(rng, vocab, 25)}",
            _perturb(rng, base, 0.05),
        ),
        _doc(
            "Beta Plan",
            f"This plan relies on the alpha design and reuses {shared} {_words(rng, vocab, 25)}",
            _perturb(rng, base, 0.05),
        ),
    ]
    for i in range(noise_docs):
        docs.append(
            _doc(
                f"Noise Doc {i} Schema",
                _words(rng, vocab, 55),
                _random_unit(rng, 32),
            )
        )
    return docs


def _corpus_with_mention_only_link(noise_docs: int, seed: int) -> list[CorpusDoc]:
    docs = _synthetic_corpus(noise_docs, seed)
    rng = random.Random(seed + 1000)
    vocab = [f"term{i}" for i in range(300)]
    docs.append(
        _doc(
            "Gamma Runbook",
            f"Operators should consult the alpha design before changes. {_words(rng, vocab, 50)}",
            _random_unit(rng, 32),
        )
    )
    return docs


def test_noisy_or_stacks_independent_evidence_and_caps():
    assert noisy_or([0.5, 0.5]) == 0.75
    assert noisy_or([0.99, 0.99]) == CONFIDENCE_CAP
    assert noisy_or([0.0, 0.0]) == 0.0


def test_signals_from_same_similarities_do_not_stack():
    both = combine({SEMANTIC: 0.9, RECIPROCAL: 0.9})
    one = combine({SEMANTIC: 0.9})
    assert both == one


def test_different_evidence_does_stack():
    embedding_only = combine({SEMANTIC: 0.6})
    with_mention = combine({SEMANTIC: 0.6, MENTION: 0.6})
    assert with_mention > embedding_only


def test_planted_link_outscores_unrelated_pairs_across_seeds():
    for seed in (1, 2, 3):
        profile = CorpusProfile(_synthetic_corpus(14, seed), seed)
        link = profile.score(0, 1)
        assert link.band == Band.HIGH_EVIDENCE
        assert link.confidence > 0.9
        noise = profile.score(2, 3)
        assert link.confidence > noise.confidence


def test_unrelated_pairs_are_mostly_below_floor():
    profile = CorpusProfile(_synthetic_corpus(14, 1), 1)
    total = 0
    surfaced = 0
    for i in range(2, profile.size()):
        for j in range(i + 1, profile.size()):
            total += 1
            if profile.score(i, j).band != Band.BELOW_FLOOR:
                surfaced += 1
    assert surfaced / total < 0.15


def test_explicit_mention_dominates_without_semantic_overlap():
    docs = _corpus_with_mention_only_link(14, 1)
    profile = CorpusProfile(docs, 1)
    breakdown = profile.score(0, len(docs) - 1)
    assert breakdown.signals[MENTION] > 0.9
    assert breakdown.signals[MENTION] > breakdown.signals[SEMANTIC]
    assert breakdown.signals[MENTION] > breakdown.signals[LEXICAL]
    assert breakdown.band != Band.BELOW_FLOOR


def test_scores_are_reproducible_for_fixed_seed():
    docs = _synthetic_corpus(10, 7)
    assert CorpusProfile(docs, 42).score(0, 1).confidence == CorpusProfile(
        docs, 42
    ).score(0, 1).confidence


def test_every_signal_is_reported():
    profile = CorpusProfile(_synthetic_corpus(10, 7), 42)
    breakdown = profile.score(0, 1)
    assert set(breakdown.signals) == {SEMANTIC, LEXICAL, MENTION, RECIPROCAL}
    assert breakdown.supporting_pairs
    assert breakdown.null_sample_size > 0


def test_band_cutoffs_stay_ordered():
    profile = CorpusProfile(_synthetic_corpus(14, 1), 1)
    assert profile.band_floor <= profile.band_high <= 1.0
