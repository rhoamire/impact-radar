package com.impactradar.service;

import org.springframework.stereotype.Component;

import com.impactradar.repository.CorpusRepository;
import com.impactradar.scoring.CorpusProfile;

/**
 * Builds the corpus profile once and reuses it until the indexed corpus
 * changes. Building it loads every chunk embedding and samples the null
 * distributions, so doing that per request does not scale past a few dozen
 * documents.
 */
@Component
public class CorpusProfileProvider {

    private record Cached(String fingerprint, long seed, CorpusProfile profile) {
    }

    private final CorpusRepository corpusRepository;
    private volatile Cached cached;

    public CorpusProfileProvider(CorpusRepository corpusRepository) {
        this.corpusRepository = corpusRepository;
    }

    public CorpusProfile current(long seed) {
        String fingerprint = corpusRepository.fingerprint();
        Cached c = cached;

        if (c != null && c.seed() == seed && c.fingerprint().equals(fingerprint)) {
            return c.profile();
        }

        synchronized (this) {
            c = cached;
            if (c != null && c.seed() == seed && c.fingerprint().equals(fingerprint)) {
                return c.profile();
            }
            CorpusProfile profile =
                    new CorpusProfile(corpusRepository.loadCurrentCorpus(), seed);
            cached = new Cached(fingerprint, seed, profile);
            return profile;
        }
    }
}
