"""Unsupervised, corpus-relative confidence scoring.

Port of CorpusDoc.java, ConfidenceBreakdown.java, and CorpusProfile.java.
"""

import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from app.scoring import mentions as doc_mentions
from app.scoring.empirical import EmpiricalDistribution
from app.scoring.tfidf import TfIdfModel

ALPHA = 0.10
TOP_K_CHUNK_PAIRS = 3
NEIGHBOUR_M = 3
MAX_NULL_PAIRS = 3000
FALSE_ALERTS_PER_DOC_FLOOR = 1.0
FALSE_ALERTS_PER_DOC_HIGH = 0.1
CONFIDENCE_CAP = 0.95
MIN_BAND_FLOOR = 0.05

SEMANTIC = "semantic"
LEXICAL = "lexical"
MENTION = "mention"
RECIPROCAL = "reciprocal"


class Band(StrEnum):
    BELOW_FLOOR = "BELOW_FLOOR"
    REVIEW = "REVIEW"
    HIGH_EVIDENCE = "HIGH_EVIDENCE"


@dataclass(frozen=True, slots=True)
class Chunk:
    index: int
    text: str
    embedding: Sequence[float]


@dataclass(frozen=True, slots=True)
class CorpusDoc:
    file_id: UUID
    name: str
    content: str
    chunks: list[Chunk]


@dataclass(frozen=True, slots=True)
class ChunkPair:
    source_chunk: int
    target_chunk: int
    similarity: float


@dataclass(frozen=True, slots=True)
class ConfidenceBreakdown:
    confidence: float
    evidence_score: float
    band: Band
    signals: dict[str, float]
    raw_values: dict[str, float]
    doc_similarity: float
    supporting_pairs: list[ChunkPair]
    null_sample_size: int
    band_floor: float
    band_high: float


@dataclass(frozen=True, slots=True)
class _PairStat:
    top_k_mean: float
    pairs: list[ChunkPair]


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b, strict=False):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def evidence_from_p_value(p: float) -> float:
    return _clamp01(1.0 - p / ALPHA)


def noisy_or_uncapped(signals: Iterable[float]) -> float:
    product = 1.0
    for s in signals:
        product *= 1.0 - _clamp01(s)
    return 1.0 - product


def noisy_or(signals: Iterable[float]) -> float:
    return min(noisy_or_uncapped(signals), CONFIDENCE_CAP)


def combine_uncapped(signals: dict[str, float]) -> float:
    embedding = max(signals.get(SEMANTIC, 0.0), signals.get(RECIPROCAL, 0.0))
    return noisy_or_uncapped(
        (
            embedding,
            signals.get(LEXICAL, 0.0),
            signals.get(MENTION, 0.0),
        )
    )


def combine(signals: dict[str, float]) -> float:
    return min(combine_uncapped(signals), CONFIDENCE_CAP)


class CorpusProfile:
    """Builds null distributions from random cross-document pairs and scores candidate pairs."""

    def __init__(self, docs: Sequence[CorpusDoc], seed: int) -> None:
        self._docs = list(docs)
        self._normalized_content = [doc_mentions.normalize_content(d.content) for d in self._docs]
        self._titles = [doc_mentions.prepare(d.name) for d in self._docs]
        self._tfidf = TfIdfModel([d.content for d in self._docs])
        self._pair_cache: dict[tuple[int, int], _PairStat] = {}
        self._rank_cache: dict[int, list[int]] = {}

        self._semantic_null: EmpiricalDistribution
        self._lexical_null: EmpiricalDistribution
        self._reciprocal_null: EmpiricalDistribution
        self._mention_base_rate = 0.5
        self.band_floor = MIN_BAND_FLOOR
        self.band_high = MIN_BAND_FLOOR
        self.null_sample_size = 0

        self._build_null(random.Random(seed))

    def size(self) -> int:
        return len(self._docs)

    def doc(self, index: int) -> CorpusDoc:
        return self._docs[index]

    def index_of(self, file_id: UUID) -> int:
        for i, d in enumerate(self._docs):
            if d.file_id == file_id:
                return i
        return -1

    def ranked_neighbours(self, i: int, limit: int) -> list[int]:
        ranks = self._ranks_for(i)
        order = [j for j in range(len(self._docs)) if j != i]
        order.sort(key=lambda j: ranks[j])
        return order[: min(limit, len(order))]

    def score(self, i: int, j: int) -> ConfidenceBreakdown:
        signals = self._score_signals(i, j)
        evidence = combine_uncapped(signals)
        confidence = min(evidence, CONFIDENCE_CAP)
        stat = self._pair_stat(i, j)

        if evidence < self.band_floor:
            band = Band.BELOW_FLOOR
        elif evidence < self.band_high:
            band = Band.REVIEW
        else:
            band = Band.HIGH_EVIDENCE

        raw = {
            SEMANTIC: stat.top_k_mean,
            LEXICAL: self._tfidf.cosine(i, j),
        }

        return ConfidenceBreakdown(
            confidence=confidence,
            evidence_score=evidence,
            band=band,
            signals=signals,
            raw_values=raw,
            doc_similarity=stat.top_k_mean,
            supporting_pairs=stat.pairs,
            null_sample_size=self.null_sample_size,
            band_floor=self.band_floor,
            band_high=self.band_high,
        )

    def _score_signals(self, i: int, j: int) -> dict[str, float]:
        stat = self._pair_stat(i, j)
        return {
            SEMANTIC: evidence_from_p_value(self._semantic_null.p_value(stat.top_k_mean)),
            LEXICAL: evidence_from_p_value(self._lexical_null.p_value(self._tfidf.cosine(i, j))),
            MENTION: self._mention_signal(i, j),
            RECIPROCAL: self._reciprocal_signal(i, j),
        }

    def _mention_signal(self, i: int, j: int) -> float:
        mentions = 0
        if doc_mentions.mentions_prepared(self._normalized_content[i], self._titles[j]):
            mentions += 1
        if doc_mentions.mentions_prepared(self._normalized_content[j], self._titles[i]):
            mentions += 1
        per_mention = 1.0 - self._mention_base_rate
        return 1.0 - math.pow(1.0 - per_mention, mentions)

    def _reciprocal_signal(self, i: int, j: int) -> float:
        if len(self._docs) - 1 <= NEIGHBOUR_M:
            return 0.0
        worst = self._worst_rank(i, j)
        if worst > NEIGHBOUR_M:
            return 0.0
        return evidence_from_p_value(self._reciprocal_null.p_value(-worst))

    def _worst_rank(self, i: int, j: int) -> int:
        return max(self._ranks_for(i)[j], self._ranks_for(j)[i])

    def _pair_stat(self, i: int, j: int) -> _PairStat:
        a, b = (i, j) if i <= j else (j, i)
        stat = self._pair_cache.get((a, b))
        if stat is None:
            stat = self._compute_pair_stat(a, b)
            self._pair_cache[(a, b)] = stat
        if i <= j:
            return stat
        flipped = [
            ChunkPair(
                source_chunk=p.target_chunk,
                target_chunk=p.source_chunk,
                similarity=p.similarity,
            )
            for p in stat.pairs
        ]
        return _PairStat(top_k_mean=stat.top_k_mean, pairs=flipped)

    def _compute_pair_stat(self, a: int, b: int) -> _PairStat:
        ca = self._docs[a].chunks
        cb = self._docs[b].chunks
        all_pairs = [
            ChunkPair(
                source_chunk=x.index,
                target_chunk=y.index,
                similarity=cosine(x.embedding, y.embedding),
            )
            for x in ca
            for y in cb
        ]
        all_pairs.sort(key=lambda p: p.similarity, reverse=True)
        top = all_pairs[: min(TOP_K_CHUNK_PAIRS, len(all_pairs))]
        mean = sum(p.similarity for p in top) / len(top) if top else 0.0
        return _PairStat(top_k_mean=mean, pairs=top)

    def _ranks_for(self, i: int) -> list[int]:
        cached = self._rank_cache.get(i)
        if cached is not None:
            return cached
        order = [j for j in range(len(self._docs)) if j != i]
        order.sort(key=lambda j: self._pair_stat(i, j).top_k_mean, reverse=True)
        ranks = [0] * len(self._docs)
        for r, j in enumerate(order):
            ranks[j] = r + 1
        self._rank_cache[i] = ranks
        return ranks

    def _build_null(self, rng: random.Random) -> None:
        n = len(self._docs)
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
        rng.shuffle(pairs)
        sample = pairs[: min(MAX_NULL_PAIRS, len(pairs))]
        self.null_sample_size = len(sample)

        split = len(sample) // 2 if len(sample) >= 4 else len(sample)
        null_pairs = sample[:split]
        band_pairs = sample[split:] if len(sample) >= 4 else sample

        semantic: list[float] = []
        lexical: list[float] = []
        reciprocal: list[float] = []
        mention_pairs = 0
        for i, j in null_pairs:
            semantic.append(self._pair_stat(i, j).top_k_mean)
            lexical.append(self._tfidf.cosine(i, j))
            reciprocal.append(-float(self._worst_rank(i, j)))
            if doc_mentions.mentions_prepared(
                self._normalized_content[i], self._titles[j]
            ) or doc_mentions.mentions_prepared(self._normalized_content[j], self._titles[i]):
                mention_pairs += 1

        self._semantic_null = EmpiricalDistribution.of(semantic)
        self._lexical_null = EmpiricalDistribution.of(lexical)
        self._reciprocal_null = EmpiricalDistribution.of(reciprocal)
        self._mention_base_rate = (mention_pairs + 1.0) / (len(null_pairs) + 2.0)

        null_evidence = [combine_uncapped(self._score_signals(i, j)) for i, j in band_pairs]
        evidence_null = EmpiricalDistribution.of(null_evidence)

        others = max(1, len(self._docs) - 1)
        resolution = 1.0 / (len(band_pairs) + 2.0)
        floor_tail = min(0.5, max(FALSE_ALERTS_PER_DOC_FLOOR / others, resolution))
        high_tail = min(floor_tail, max(FALSE_ALERTS_PER_DOC_HIGH / others, resolution))

        floor_q = evidence_null.quantile(1.0 - floor_tail)
        high_q = evidence_null.quantile(1.0 - high_tail)

        self.band_floor = MIN_BAND_FLOOR if math.isnan(floor_q) else max(floor_q, MIN_BAND_FLOOR)
        self.band_high = self.band_floor if math.isnan(high_q) else max(high_q, self.band_floor)
