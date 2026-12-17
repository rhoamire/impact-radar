"""Empirical distribution over random (null) document pairs.

Port of EmpiricalDistribution.java.
"""

import math
from bisect import bisect_left
from collections.abc import Iterable


class EmpiricalDistribution:
    """Sorted sample of null-pair statistics with add-one smoothed p-values."""

    def __init__(self, sorted_values: list[float]) -> None:
        self._sorted = sorted_values

    @classmethod
    def of(cls, values: Iterable[float | None]) -> "EmpiricalDistribution":
        cleaned = [float(v) for v in values if v is not None and not math.isnan(v)]
        cleaned.sort()
        return cls(cleaned)

    def size(self) -> int:
        return len(self._sorted)

    def p_value(self, x: float) -> float:
        """Smoothed empirical one-sided p-value: P(null >= x), in (0, 1)."""
        n = len(self._sorted)
        greater_or_equal = n - bisect_left(self._sorted, x)
        return (greater_or_equal + 1.0) / (n + 2.0)

    def percentile(self, x: float) -> float:
        """Smoothed percentile, 1 - p_value. An empty sample gives 0.5."""
        return 1.0 - self.p_value(x)

    def quantile(self, q: float) -> float:
        """Value at quantile q in [0, 1]; NaN when the sample is empty."""
        if not self._sorted:
            return float("nan")
        clamped = max(0.0, min(1.0, q))
        index = int(math.ceil(clamped * (len(self._sorted) - 1)))
        return self._sorted[index]
