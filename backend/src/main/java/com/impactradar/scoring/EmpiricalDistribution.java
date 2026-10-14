package com.impactradar.scoring;

import java.util.Arrays;
import java.util.Collection;

/**
 * Empirical distribution of a statistic over random (null) document pairs.
 *
 * Used to express "how unusual is this value for THIS corpus". The
 * percentile is smoothed (add-one) so a tiny null sample never produces
 * an overconfident 0 or 1, and an empty sample is maximally uninformative.
 */
public final class EmpiricalDistribution {

    private final double[] sorted;

    private EmpiricalDistribution(double[] sorted) {
        this.sorted = sorted;
    }

    public static EmpiricalDistribution of(Collection<Double> values) {
        double[] array = values.stream()
                .filter(v -> v != null && !Double.isNaN(v))
                .mapToDouble(Double::doubleValue)
                .toArray();
        Arrays.sort(array);
        return new EmpiricalDistribution(array);
    }

    public int size() {
        return sorted.length;
    }

    /**
     * Smoothed empirical one-sided p-value: P(null >= x), in (0, 1).
     *
     * Ties count as AT LEAST as extreme. With discrete statistics such as
     * neighbour ranks, many random pairs share the extreme value; counting
     * only strictly larger values would call a perfectly ordinary
     * mutual-nearest-neighbour pair "never seen under the null".
     */
    public double pValue(double x) {
        int n = sorted.length;
        int greaterOrEqual = n - lowerBound(x);
        return (greaterOrEqual + 1.0) / (n + 2.0);
    }

    /**
     * Smoothed percentile, 1 - pValue. Higher means more unusual (further
     * into the upper tail of the null). An empty sample gives 0.5.
     */
    public double percentile(double x) {
        return 1.0 - pValue(x);
    }

    /** Value at quantile q in [0,1]; NaN when the sample is empty. */
    public double quantile(double q) {
        if (sorted.length == 0) {
            return Double.NaN;
        }
        double clamped = Math.max(0.0, Math.min(1.0, q));
        int index = (int) Math.ceil(clamped * (sorted.length - 1));
        return sorted[index];
    }

    /** Number of elements strictly less than x. */
    private int lowerBound(double x) {
        int lo = 0;
        int hi = sorted.length;
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if (sorted[mid] < x) {
                lo = mid + 1;
            } else {
                hi = mid;
            }
        }
        return lo;
    }
}
