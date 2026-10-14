package com.impactradar.scoring;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.concurrent.ConcurrentHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;

import com.impactradar.scoring.ConfidenceBreakdown.Band;
import com.impactradar.scoring.ConfidenceBreakdown.ChunkPair;

/**
 * Unsupervised, corpus-relative confidence.
 *
 * Nothing here is trained and no labels are used. For one corpus it:
 *
 *  1. samples random cross-document pairs to build a NULL distribution for
 *     each pair statistic (semantic, lexical) and a base rate for mentions;
 *  2. converts each statistic into an evidence value s in [0,1] using the
 *     empirical one-sided p-value against that null:
 *         s = max(0, 1 - p / ALPHA)
 *     so a pair only earns evidence once it is in the top ALPHA of chance;
 *  3. combines evidence with noisy-OR:
 *         c = 1 - prod(1 - f_k)   over independent evidence FAMILIES
 *  4. derives the review band from the corpus's own null confidence
 *     distribution, sized by a per-document false-alert budget, rather than
 *     fixed cutoffs.
 *
 * Signals: top-k chunk-pair embedding similarity, TF-IDF overlap,
 * explicit mention of the other document's title, reciprocal
 * nearest-neighbour rank.
 *
 * Signals computed from the same underlying numbers are NOT independent.
 * Reciprocal rank is a function of the embedding similarities, so it is
 * grouped with the semantic signal into one "embedding" family and the
 * family contributes max(semantic, reciprocal). Without this, pure-noise
 * corpora produced confidence up to the cap because the top pairs by
 * similarity are also mutual nearest neighbours. Only different evidence
 * sources (embedding, lexical, explicit mention) stack under noisy-OR.
 * Lexical and embedding evidence are still correlated on real text, so
 * stacked confidence can be somewhat optimistic; every signal is stored
 * so that is visible rather than hidden.
 *
 * The null assumes most random document pairs are unrelated. In a corpus
 * where many pairs are truly linked, the null is contaminated and the
 * band becomes conservative.
 */
public final class CorpusProfile {

    /** Evidence starts accruing in the top ALPHA of the null distribution. */
    static final double ALPHA = 0.10;
    static final int TOP_K_CHUNK_PAIRS = 3;
    static final int NEIGHBOUR_M = 3;
    /**
     * Null sample size. The review band sits far in the tail of the null
     * (see FALSE_ALERTS_PER_DOC_*), so the sample must be large enough to
     * resolve it: with N documents the floor is the 1 - 1/(N-1) quantile.
     */
    static final int MAX_NULL_PAIRS = 3000;
    /**
     * Review band as a per-DOCUMENT false-alert budget, not a per-pair rate.
     * A fixed pair-level rate (say 5%) means 0.05 x N(N-1)/2 spurious
     * candidates, which explodes quadratically with corpus size. Instead the
     * floor is the quantile at which a random document would see about
     * FALSE_ALERTS_PER_DOC_FLOOR spurious candidates, and HIGH_EVIDENCE is
     * ten times stricter.
     */
    static final double FALSE_ALERTS_PER_DOC_FLOOR = 1.0;
    static final double FALSE_ALERTS_PER_DOC_HIGH = 0.1;
    /** Never claim certainty from heuristic evidence. */
    static final double CONFIDENCE_CAP = 0.95;
    /** Guards against a degenerate null (e.g. tiny corpus). */
    static final double MIN_BAND_FLOOR = 0.05;

    public static final String SEMANTIC = "semantic";
    public static final String LEXICAL = "lexical";
    public static final String MENTION = "mention";
    public static final String RECIPROCAL = "reciprocal";

    private final List<CorpusDoc> docs;
    private final String[] normalizedContent;
    private final DocumentMentions.PreparedTitle[] titles;
    private final TfIdfModel tfidf;
    // Concurrent so one cached profile can serve parallel requests.
    private final Map<Long, PairStat> pairCache = new ConcurrentHashMap<>();
    private final Map<Integer, int[]> rankCache = new ConcurrentHashMap<>();

    private EmpiricalDistribution semanticNull;
    private EmpiricalDistribution lexicalNull;
    private EmpiricalDistribution reciprocalNull;
    private double mentionBaseRate = 0.5;
    private double bandFloor = MIN_BAND_FLOOR;
    private double bandHigh = MIN_BAND_FLOOR;
    private int nullSampleSize;

    public CorpusProfile(List<CorpusDoc> docs, long seed) {
        this.docs = List.copyOf(docs);
        this.normalizedContent = docs.stream()
                .map(d -> DocumentMentions.normalizeContent(d.content()))
                .toArray(String[]::new);
        this.titles = docs.stream()
                .map(d -> DocumentMentions.prepare(d.name()))
                .toArray(DocumentMentions.PreparedTitle[]::new);
        this.tfidf = new TfIdfModel(docs.stream().map(CorpusDoc::content).toList());
        buildNull(new Random(seed));
    }

    public int size() {
        return docs.size();
    }

    public CorpusDoc doc(int index) {
        return docs.get(index);
    }

    public int indexOf(java.util.UUID fileId) {
        for (int i = 0; i < docs.size(); i++) {
            if (docs.get(i).fileId().equals(fileId)) {
                return i;
            }
        }
        return -1;
    }

    public double bandFloor() {
        return bandFloor;
    }

    public double bandHigh() {
        return bandHigh;
    }

    public int nullSampleSize() {
        return nullSampleSize;
    }

    /** Other documents ordered by document-level similarity to doc i, best first. */
    public List<Integer> rankedNeighbours(int i, int limit) {
        int[] ranks = ranksFor(i);
        List<Integer> order = new ArrayList<>();
        for (int j = 0; j < docs.size(); j++) {
            if (j != i) {
                order.add(j);
            }
        }
        order.sort(Comparator.comparingInt(j -> ranks[j]));
        return order.subList(0, Math.min(limit, order.size()));
    }

    public ConfidenceBreakdown score(int i, int j) {
        Map<String, Double> signals = scoreSignals(i, j);
        double evidence = combineUncapped(signals);
        double confidence = Math.min(evidence, CONFIDENCE_CAP);
        PairStat stat = pairStat(i, j);

        // The band uses the UNCAPPED evidence. Capped confidence ties at the
        // cap, which makes a deep-tail cutoff impossible to place.
        Band band;
        if (evidence < bandFloor) {
            band = Band.BELOW_FLOOR;
        } else if (evidence < bandHigh) {
            band = Band.REVIEW;
        } else {
            band = Band.HIGH_EVIDENCE;
        }

        Map<String, Double> raw = new LinkedHashMap<>();
        raw.put(SEMANTIC, stat.topKMean());
        raw.put(LEXICAL, tfidf.cosine(i, j));

        return new ConfidenceBreakdown(
                confidence,
                evidence,
                band,
                signals,
                raw,
                stat.topKMean(),
                stat.pairs(),
                nullSampleSize,
                bandFloor,
                bandHigh
        );
    }

    /**
     * Noisy-OR across independent evidence families. The embedding family
     * is max(semantic, reciprocal) because both derive from the same
     * similarity numbers.
     */
    static double combine(Map<String, Double> signals) {
        return Math.min(combineUncapped(signals), CONFIDENCE_CAP);
    }

    /** Same combination without the display cap; used for the review band. */
    static double combineUncapped(Map<String, Double> signals) {
        double embedding = Math.max(
                signals.getOrDefault(SEMANTIC, 0.0),
                signals.getOrDefault(RECIPROCAL, 0.0)
        );
        return noisyOrUncapped(List.of(
                embedding,
                signals.getOrDefault(LEXICAL, 0.0),
                signals.getOrDefault(MENTION, 0.0)
        ));
    }

    static double noisyOrUncapped(Iterable<Double> signals) {
        double product = 1.0;
        for (double s : signals) {
            product *= 1.0 - clamp01(s);
        }
        return 1.0 - product;
    }

    /** c = 1 - prod(1 - s_i), capped. */
    public static double noisyOr(Iterable<Double> signals) {
        return Math.min(noisyOrUncapped(signals), CONFIDENCE_CAP);
    }

    /** Evidence from an empirical p-value: 0 outside the top ALPHA of the null. */
    static double evidenceFromPValue(double p) {
        return clamp01(1.0 - p / ALPHA);
    }

    // ---------------------------------------------------------------- signals

    private Map<String, Double> scoreSignals(int i, int j) {
        Map<String, Double> s = new LinkedHashMap<>();

        PairStat stat = pairStat(i, j);
        s.put(SEMANTIC, evidenceFromPValue(semanticNull.pValue(stat.topKMean())));
        s.put(LEXICAL, evidenceFromPValue(lexicalNull.pValue(tfidf.cosine(i, j))));
        s.put(MENTION, mentionSignal(i, j));
        s.put(RECIPROCAL, reciprocalSignal(i, j));

        return s;
    }

    private double mentionSignal(int i, int j) {
        int mentions = 0;
        if (DocumentMentions.mentions(normalizedContent[i], titles[j])) {
            mentions++;
        }
        if (DocumentMentions.mentions(normalizedContent[j], titles[i])) {
            mentions++;
        }
        // Each direction is independent evidence worth (1 - base rate):
        // in a corpus where everything mentions everything, it is worth little.
        double perMention = 1.0 - mentionBaseRate;
        return 1.0 - Math.pow(1.0 - perMention, mentions);
    }

    private double reciprocalSignal(int i, int j) {
        if (docs.size() - 1 <= NEIGHBOUR_M) {
            return 0.0; // top-m is trivially satisfied; no information
        }
        int worst = worstRank(i, j);
        if (worst > NEIGHBOUR_M) {
            return 0.0;
        }
        // Calibrated against how often RANDOM pairs are this mutual-close;
        // in a noise-only corpus mutual top-1 pairs occur by chance.
        return evidenceFromPValue(reciprocalNull.pValue(-worst));
    }

    private int worstRank(int i, int j) {
        return Math.max(ranksFor(i)[j], ranksFor(j)[i]);
    }

    // ------------------------------------------------------------ pair stats

    private record PairStat(double topKMean, List<ChunkPair> pairs) {
    }

    private PairStat pairStat(int i, int j) {
        int a = Math.min(i, j);
        int b = Math.max(i, j);
        long key = ((long) a << 32) | b;
        PairStat cached = pairCache.get(key);
        PairStat stat = cached != null ? cached : computePairStat(a, b);
        if (cached == null) {
            pairCache.put(key, stat);
        }
        // report chunk pairs from the caller's (i, j) perspective
        if (i <= j) {
            return stat;
        }
        List<ChunkPair> flipped = stat.pairs().stream()
                .map(p -> new ChunkPair(p.targetChunk(), p.sourceChunk(), p.similarity()))
                .toList();
        return new PairStat(stat.topKMean(), flipped);
    }

    private PairStat computePairStat(int a, int b) {
        List<CorpusDoc.Chunk> ca = docs.get(a).chunks();
        List<CorpusDoc.Chunk> cb = docs.get(b).chunks();
        List<ChunkPair> all = new ArrayList<>();
        for (CorpusDoc.Chunk x : ca) {
            for (CorpusDoc.Chunk y : cb) {
                all.add(new ChunkPair(x.index(), y.index(), cosine(x.embedding(), y.embedding())));
            }
        }
        all.sort(Comparator.comparingDouble(ChunkPair::similarity).reversed());
        List<ChunkPair> top = all.subList(0, Math.min(TOP_K_CHUNK_PAIRS, all.size()));
        double mean = top.stream().mapToDouble(ChunkPair::similarity).average().orElse(0.0);
        return new PairStat(mean, List.copyOf(top));
    }

    /** rank[j] = 1-based rank of doc j among doc i's neighbours (rank[i] = 0). */
    private int[] ranksFor(int i) {
        int[] cached = rankCache.get(i);
        if (cached != null) {
            return cached;
        }
        List<Integer> order = new ArrayList<>();
        for (int j = 0; j < docs.size(); j++) {
            if (j != i) {
                order.add(j);
            }
        }
        order.sort(Comparator.comparingDouble((Integer j) -> pairStat(i, j).topKMean()).reversed());
        int[] ranks = new int[docs.size()];
        for (int r = 0; r < order.size(); r++) {
            ranks[order.get(r)] = r + 1;
        }
        rankCache.put(i, ranks);
        return ranks;
    }

    // ------------------------------------------------------------------ null

    private void buildNull(Random random) {
        int n = docs.size();
        List<int[]> pairs = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            for (int j = i + 1; j < n; j++) {
                pairs.add(new int[] {i, j});
            }
        }
        java.util.Collections.shuffle(pairs, random);
        List<int[]> sample = pairs.subList(0, Math.min(MAX_NULL_PAIRS, pairs.size()));
        nullSampleSize = sample.size();

        /*
         * Split the sample. One half builds the null distributions; the
         * other half, scored AGAINST those nulls, sets the review band. A
         * pair scored against a null that contains itself looks slightly
         * less extreme than a genuinely new pair, so using one sample for
         * both biased the floor low and let too many real candidates
         * through, increasingly so as the corpus grew.
         */
        int split = sample.size() >= 4 ? sample.size() / 2 : sample.size();
        List<int[]> nullPairs = sample.subList(0, split);
        List<int[]> bandPairs = sample.size() >= 4 ? sample.subList(split, sample.size()) : sample;

        List<Double> semantic = new ArrayList<>();
        List<Double> lexical = new ArrayList<>();
        List<Double> reciprocal = new ArrayList<>();
        int mentionPairs = 0;
        for (int[] p : nullPairs) {
            semantic.add(pairStat(p[0], p[1]).topKMean());
            lexical.add(tfidf.cosine(p[0], p[1]));
            reciprocal.add(-(double) worstRank(p[0], p[1]));
            if (DocumentMentions.mentions(normalizedContent[p[0]], titles[p[1]])
                    || DocumentMentions.mentions(normalizedContent[p[1]], titles[p[0]])) {
                mentionPairs++;
            }
        }
        semanticNull = EmpiricalDistribution.of(semantic);
        lexicalNull = EmpiricalDistribution.of(lexical);
        reciprocalNull = EmpiricalDistribution.of(reciprocal);
        // add-one smoothing; an empty sample gives 0.5 (uninformative)
        mentionBaseRate = (mentionPairs + 1.0) / (nullPairs.size() + 2.0);

        List<Double> nullEvidence = new ArrayList<>();
        for (int[] p : bandPairs) {
            nullEvidence.add(combineUncapped(scoreSignals(p[0], p[1])));
        }
        EmpiricalDistribution evidenceNull = EmpiricalDistribution.of(nullEvidence);

        // Tail probability allowed per pair so a random document sees about
        // FALSE_ALERTS_PER_DOC_* spurious candidates, but never below what
        // the band sample can resolve.
        int others = Math.max(1, docs.size() - 1);
        double resolution = 1.0 / (bandPairs.size() + 2.0);
        double floorTail = Math.min(0.5, Math.max(FALSE_ALERTS_PER_DOC_FLOOR / others, resolution));
        double highTail = Math.min(floorTail, Math.max(FALSE_ALERTS_PER_DOC_HIGH / others, resolution));

        double floorQ = evidenceNull.quantile(1.0 - floorTail);
        double highQ = evidenceNull.quantile(1.0 - highTail);

        bandFloor = Double.isNaN(floorQ) ? MIN_BAND_FLOOR : Math.max(floorQ, MIN_BAND_FLOOR);
        bandHigh = Double.isNaN(highQ) ? bandFloor : Math.max(highQ, bandFloor);
    }

    // ------------------------------------------------------------------ math

    static double cosine(float[] a, float[] b) {
        double dot = 0.0;
        double na = 0.0;
        double nb = 0.0;
        int len = Math.min(a.length, b.length);
        for (int k = 0; k < len; k++) {
            dot += a[k] * b[k];
            na += a[k] * a[k];
            nb += b[k] * b[k];
        }
        if (na == 0.0 || nb == 0.0) {
            return 0.0;
        }
        return dot / (Math.sqrt(na) * Math.sqrt(nb));
    }

    private static double clamp01(double v) {
        return Math.max(0.0, Math.min(1.0, v));
    }
}
