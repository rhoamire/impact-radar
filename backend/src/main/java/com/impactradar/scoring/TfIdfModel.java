package com.impactradar.scoring;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Corpus-level TF-IDF vectors (sublinear tf, smoothed idf) with cosine similarity. */
public final class TfIdfModel {

    private final List<Map<String, Double>> vectors;

    public TfIdfModel(List<String> documents) {
        int n = documents.size();
        List<Map<String, Integer>> tfs = documents.stream()
                .map(d -> TextTerms.counts(TextTerms.contentWords(d)))
                .toList();

        Map<String, Integer> df = new HashMap<>();
        for (Map<String, Integer> tf : tfs) {
            for (String term : tf.keySet()) {
                df.merge(term, 1, Integer::sum);
            }
        }

        this.vectors = tfs.stream().map(tf -> {
            Map<String, Double> v = new HashMap<>();
            double norm = 0.0;
            for (Map.Entry<String, Integer> e : tf.entrySet()) {
                double idf = Math.log((1.0 + n) / (1.0 + df.get(e.getKey()))) + 1.0;
                double w = (1.0 + Math.log(e.getValue())) * idf;
                v.put(e.getKey(), w);
                norm += w * w;
            }
            double inv = norm == 0.0 ? 0.0 : 1.0 / Math.sqrt(norm);
            v.replaceAll((k, w) -> w * inv);
            return v;
        }).toList();
    }

    public double cosine(int i, int j) {
        Map<String, Double> a = vectors.get(i);
        Map<String, Double> b = vectors.get(j);
        Map<String, Double> small = a.size() <= b.size() ? a : b;
        Map<String, Double> large = small == a ? b : a;
        double dot = 0.0;
        for (Map.Entry<String, Double> e : small.entrySet()) {
            Double other = large.get(e.getKey());
            if (other != null) {
                dot += e.getValue() * other;
            }
        }
        return dot;
    }
}
