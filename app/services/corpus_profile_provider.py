"""Caches the CorpusProfile until the indexed corpus fingerprint changes.

Port of CorpusProfileProvider.java.
"""

import asyncio
from dataclasses import dataclass

from psycopg import AsyncConnection

from app.repositories import corpus as corpus_repo
from app.scoring.corpus_profile import CorpusProfile


@dataclass(frozen=True, slots=True)
class _Cached:
    fingerprint: str
    seed: int
    profile: CorpusProfile


class CorpusProfileProvider:
    def __init__(self) -> None:
        self._cached: _Cached | None = None
        self._lock = asyncio.Lock()

    async def current(self, conn: AsyncConnection, seed: int) -> CorpusProfile:
        fp = await corpus_repo.fingerprint(conn)
        cached = self._cached
        if cached is not None and cached.seed == seed and cached.fingerprint == fp:
            return cached.profile

        async with self._lock:
            cached = self._cached
            if cached is not None and cached.seed == seed and cached.fingerprint == fp:
                return cached.profile
            docs = await corpus_repo.load_current_corpus(conn)
            profile = CorpusProfile(docs, seed)
            self._cached = _Cached(fingerprint=fp, seed=seed, profile=profile)
            return profile


_default_provider = CorpusProfileProvider()


def get_profile_provider() -> CorpusProfileProvider:
    return _default_provider
