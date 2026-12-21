"""Statistics for the marks. Pure."""

from __future__ import annotations

from scipy.stats import beta


def cp_upper(flags: int, n: int, confidence: float = 0.95) -> float:
    """One-sided Clopper-Pearson upper bound on a rate, from ``flags`` of ``n``."""
    if n <= 0:
        raise ValueError("n must be positive")
    if flags >= n:
        return 1.0
    return float(beta.ppf(confidence, flags + 1, n - flags))


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Two-sided 95% Wilson interval for a rate ``k`` of ``n`` (honest on small sets)."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (max(0.0, c - h), min(1.0, c + h))
