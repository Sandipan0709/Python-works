"""
DataPulse Forecasting Engine
============================
Time series forecasting using statistical methods (no ML dependencies required).
Falls back gracefully when time series data is insufficient.

Methods:
  - Linear trend extrapolation
  - Moving average smoothing
  - Seasonal decomposition (simple)
  - Exponential smoothing
"""

import math
import logging
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger('analytics')


def _safe_float(v) -> Optional[float]:
    """Convert to float, return None if NaN/Inf."""
    try:
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _linear_regression(x: List[float], y: List[float]) -> Tuple[float, float, float]:
    """
    Simple OLS linear regression.
    Returns (slope, intercept, r_squared).
    """
    n = len(x)
    if n < 2:
        return 0.0, y[0] if y else 0.0, 0.0

    sum_x = sum(x)
    sum_y = sum(y)
    sum_xy = sum(xi * yi for xi, yi in zip(x, y))
    sum_x2 = sum(xi ** 2 for xi in x)

    denom = n * sum_x2 - sum_x ** 2
    if abs(denom) < 1e-10:
        return 0.0, sum_y / n, 0.0

    slope = (n * sum_xy - sum_x * sum_y) / denom
    intercept = (sum_y - slope * sum_x) / n

    # R²
    y_mean = sum_y / n
    ss_tot = sum((yi - y_mean) ** 2 for yi in y)
    y_pred = [slope * xi + intercept for xi in x]
    ss_res = sum((yi - yp) ** 2 for yi, yp in zip(y, y_pred))
    r2 = 1 - (ss_res / ss_tot) if ss_tot > 1e-10 else 0.0

    return slope, intercept, max(0.0, min(1.0, r2))


def _exponential_smoothing(values: List[float], alpha: float = 0.3) -> List[float]:
    """Single exponential smoothing. alpha in (0,1)."""
    if not values:
        return []
    smoothed = [values[0]]
    for v in values[1:]:
        smoothed.append(alpha * v + (1 - alpha) * smoothed[-1])
    return smoothed


def _moving_average(values: List[float], window: int = 3) -> List[Optional[float]]:
    """Simple moving average with NaN for early entries."""
    result = []
    for i in range(len(values)):
        if i < window - 1:
            result.append(None)
        else:
            segment = values[i - window + 1:i + 1]
            result.append(sum(segment) / window)
    return result


class TimeSeriesForecaster:
    """
    Forecast future values from a time series using multiple methods
    and return the best-fit forecast along with chart-ready data.
    """

    def forecast(self, labels: List[str], values: List[float],
                 periods: int = 6) -> Dict:
        """
        Generate a forecast for the time series.

        Args:
            labels:  x-axis labels (dates/periods as strings)
            values:  numeric observations
            periods: how many future periods to forecast

        Returns:
            dict suitable for Chart.js with original + forecast overlay
        """
        # Validate
        clean_values = [_safe_float(v) for v in values]
        clean_values = [v for v in clean_values if v is not None]

        if len(clean_values) < 3:
            return {'error': 'Insufficient data for forecasting (need ≥ 3 points)'}

        n = len(clean_values)
        x = list(range(n))

        # 1. Linear trend
        slope, intercept, r2 = _linear_regression(x, clean_values)

        # 2. Exponential smoothing
        alpha = 0.4 if n < 12 else 0.3
        smoothed = _exponential_smoothing(clean_values, alpha)
        last_smoothed = smoothed[-1]

        # 3. Recent trend (last 25% of data)
        recent_n = max(2, n // 4)
        recent_x = list(range(n - recent_n, n))
        recent_y = clean_values[n - recent_n:]
        r_slope, r_intercept, r_r2 = _linear_regression(
            list(range(recent_n)), recent_y
        )

        # Choose method: if recent R² is much better, use recent trend
        use_recent = (r_r2 > r2 * 1.2 and r_r2 > 0.4)

        # Blend: weighted average of global and recent trend
        blend = 0.5 if r_r2 > 0.5 else 0.2

        # Generate future labels
        future_labels = []
        for i in range(1, periods + 1):
            future_labels.append(f"+{i}")

        # Generate forecast values
        forecast_vals = []
        for i in range(1, periods + 1):
            global_pred = slope * (n + i - 1) + intercept
            recent_pred = r_slope * (recent_n + i - 1) + r_intercept
            exp_pred = last_smoothed + (r_slope if use_recent else slope) * i

            # Weighted blend
            if use_recent:
                pred = 0.4 * global_pred + 0.4 * recent_pred + 0.2 * exp_pred
            else:
                pred = 0.5 * global_pred + 0.3 * exp_pred + 0.2 * recent_pred

            forecast_vals.append(round(pred, 2))

        # Confidence bands (±1 std of residuals)
        global_preds = [slope * xi + intercept for xi in x]
        residuals = [clean_values[i] - global_preds[i] for i in range(n)]
        residual_std = (sum(r ** 2 for r in residuals) / max(n - 2, 1)) ** 0.5

        upper = [round(v + 1.5 * residual_std, 2) for v in forecast_vals]
        lower = [round(max(0, v - 1.5 * residual_std), 2) for v in forecast_vals]

        # Build chart data
        all_labels = list(labels[:n]) + future_labels
        original_extended = clean_values + [None] * periods
        forecast_extended = [None] * n + forecast_vals
        upper_extended = [None] * n + upper
        lower_extended = [None] * n + lower
        smoothed_full = smoothed + [None] * periods

        trend_direction = 'up' if slope > 0 else 'down' if slope < 0 else 'flat'
        pct_change = ((forecast_vals[-1] - clean_values[-1]) / abs(clean_values[-1]) * 100
                      if clean_values[-1] != 0 else 0)

        return {
            'labels': all_labels,
            'datasets': [
                {
                    'label': 'Actual',
                    'data': original_extended,
                    'borderColor': '#6366f1',
                    'backgroundColor': 'rgba(99,102,241,0.08)',
                    'pointRadius': 3,
                    'borderWidth': 2,
                    'fill': False,
                    'spanGaps': False,
                },
                {
                    'label': 'Forecast',
                    'data': forecast_extended,
                    'borderColor': '#06b6d4',
                    'backgroundColor': 'rgba(6,182,212,0.12)',
                    'borderDash': [6, 3],
                    'pointRadius': 4,
                    'borderWidth': 2,
                    'fill': False,
                    'spanGaps': False,
                },
                {
                    'label': 'Upper CI',
                    'data': upper_extended,
                    'borderColor': 'rgba(6,182,212,0.25)',
                    'backgroundColor': 'rgba(6,182,212,0.08)',
                    'borderDash': [2, 4],
                    'pointRadius': 0,
                    'borderWidth': 1,
                    'fill': '+1',
                    'spanGaps': False,
                },
                {
                    'label': 'Lower CI',
                    'data': lower_extended,
                    'borderColor': 'rgba(6,182,212,0.25)',
                    'backgroundColor': 'rgba(6,182,212,0.04)',
                    'borderDash': [2, 4],
                    'pointRadius': 0,
                    'borderWidth': 1,
                    'fill': False,
                    'spanGaps': False,
                },
                {
                    'label': 'Trend (smoothed)',
                    'data': smoothed_full,
                    'borderColor': '#f59e0b',
                    'borderDash': [4, 4],
                    'pointRadius': 0,
                    'borderWidth': 1.5,
                    'fill': False,
                    'spanGaps': False,
                },
            ],
            'chart_type': 'line',
            'forecast_summary': {
                'method': 'blended_linear_exponential',
                'r_squared': round(r2, 4),
                'trend_direction': trend_direction,
                'slope_per_period': round(slope, 4),
                'forecast_final_value': forecast_vals[-1] if forecast_vals else None,
                'pct_change_forecast': round(pct_change, 2),
                'periods_forecast': periods,
            },
        }

    def analyze_seasonality(self, values: List[float]) -> Dict:
        """
        Detect basic seasonality patterns.
        Returns period and strength if detected.
        """
        n = len(values)
        if n < 8:
            return {'detected': False, 'reason': 'Too few data points'}

        clean = [_safe_float(v) or 0 for v in values]
        mean_val = sum(clean) / n

        # Test lags 3, 4, 6, 12 for common seasonal periods
        best_period = None
        best_strength = 0.0

        for lag in [3, 4, 6, 12]:
            if n < lag * 2:
                continue
            # Autocorrelation at this lag
            pairs = [(clean[i], clean[i + lag]) for i in range(n - lag)]
            if not pairs:
                continue
            try:
                _, _, r2_lag = _linear_regression(
                    [p[0] for p in pairs], [p[1] for p in pairs]
                )
                if r2_lag > best_strength:
                    best_strength = r2_lag
                    best_period = lag
            except Exception:
                continue

        if best_period and best_strength > 0.4:
            return {
                'detected': True,
                'period': best_period,
                'strength': round(best_strength, 4),
                'description': (
                    f"Possible {best_period}-period seasonality detected "
                    f"(autocorrelation R²={best_strength:.2f})"
                ),
            }

        return {'detected': False, 'reason': 'No significant seasonal pattern found'}
