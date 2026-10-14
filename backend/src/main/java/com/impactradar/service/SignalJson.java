package com.impactradar.service;

import java.util.List;
import java.util.Locale;
import java.util.Map;

import com.impactradar.scoring.ConfidenceBreakdown.ChunkPair;

/** Minimal JSON writers for the two small structures stored on candidates. */
final class SignalJson {

    private SignalJson() {
    }

    static String signals(Map<String, Double> signals) {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Double> e : signals.entrySet()) {
            if (!first) {
                sb.append(',');
            }
            first = false;
            sb.append('"').append(escape(e.getKey())).append("\":")
                    .append(number(e.getValue()));
        }
        return sb.append('}').toString();
    }

    static String chunkPairs(List<ChunkPair> pairs) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < pairs.size(); i++) {
            ChunkPair p = pairs.get(i);
            if (i > 0) {
                sb.append(',');
            }
            sb.append("{\"sourceChunk\":").append(p.sourceChunk())
                    .append(",\"targetChunk\":").append(p.targetChunk())
                    .append(",\"similarity\":").append(number(p.similarity()))
                    .append('}');
        }
        return sb.append(']').toString();
    }

    private static String number(double v) {
        if (Double.isNaN(v) || Double.isInfinite(v)) {
            return "0";
        }
        return String.format(Locale.ROOT, "%.5f", v);
    }

    private static String escape(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
