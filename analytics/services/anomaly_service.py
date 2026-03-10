"""
Anomaly Detection Service
==========================
Orchestrates statistical detection + AI explanation for dataset anomalies.
"""

import logging
from typing import Dict, List, Optional

from django.core.cache import cache

logger = logging.getLogger("analytics")

CACHE_TTL = 60 * 60  # 1 hour


class AnomalyService:
    """
    Detect and explain anomalies in dataset analytics results.
    Combines Z-score/IQR statistical detection with AI narrative.
    """

    def analyze(self, analytics_result) -> Dict:
        """
        Run full anomaly analysis on an analytics result.
        Returns: anomalies list, severity, AI explanation, recommendations.
        """
        from analytics.ai_engine import detect_anomalies

        cache_key = f"anomalies:{analytics_result.id}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        result = detect_anomalies(
            profile=analytics_result.profile_data,
            column_roles=analytics_result.column_roles,
            dataset_name=analytics_result.dataset.name,
            statistical_anomalies=[],
        )

        cache.set(cache_key, result, CACHE_TTL)
        return result

    def get_time_series_anomalies(
        self,
        labels: List[str],
        values: List[float],
        sensitivity: float = 2.5,
    ) -> List[Dict]:
        """
        Detect anomalies in a time series using rolling Z-score.

        Args:
            labels: Time period labels
            values: Metric values per period
            sensitivity: Z-score threshold (lower = more sensitive)

        Returns:
            List of anomaly dicts with index, label, value, z_score, severity
        """
        if len(values) < 4:
            return []

        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        std = variance ** 0.5

        if std == 0:
            return []

        anomalies = []
        for i, (label, value) in enumerate(zip(labels, values)):
            z_score = abs(value - mean) / std
            if z_score > sensitivity:
                direction = "spike" if value > mean else "drop"
                anomalies.append({
                    "index": i,
                    "label": label,
                    "value": round(value, 4),
                    "mean": round(mean, 4),
                    "z_score": round(z_score, 2),
                    "direction": direction,
                    "severity": "high" if z_score > 4 else "medium",
                    "description": (
                        f"Unexpected {direction} at {label}: "
                        f"value={value:.2f} is {z_score:.1f}σ from mean ({mean:.2f})"
                    ),
                })

        return sorted(anomalies, key=lambda x: -x["z_score"])
