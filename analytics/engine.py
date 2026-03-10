"""
Analytics Engine — DataPulse
=============================
Five-class pipeline:
  DataProcessor      → Load, clean, validate raw files
  DataProfiler       → Statistical profiling per column
  InsightGenerator   → Plain-English business insights
  ChartDataBuilder   → JSON-safe chart payloads
  AnalyticsOrchestrator → Coordinate all of the above

All public methods return plain Python dicts/lists with only
JSON-native types (str, int, float, bool, None, list, dict).
The safe_serialize() utility enforces this at the boundary.
"""

import json
import logging
import math
import os
import numpy as np
import pandas as pd
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger('analytics')


# ─── Universal JSON Serializer ───────────────────────────────────────────────

def _coerce(obj: Any) -> Any:
    """Recursively convert non-JSON-native types to safe equivalents."""
    # numpy scalars
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return [_coerce(x) for x in obj.tolist()]
    # pandas Timestamp / Period / Interval
    if isinstance(obj, (pd.Timestamp, pd.Period)):
        return str(obj)
    if isinstance(obj, pd.Interval):
        return str(obj)
    if isinstance(obj, pd.Series):
        return [_coerce(x) for x in obj.tolist()]
    # Python builtins that may contain bad values
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {str(k): _coerce(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_coerce(x) for x in obj]
    # datetime
    if isinstance(obj, datetime):
        return obj.isoformat()
    return obj


def safe_serialize(data: Any) -> Any:
    """
    Make any nested Python structure safe for Django JSONField / json.dumps.
    Round-trips through json to guarantee no surprises.
    """
    cleaned = _coerce(data)
    # Round-trip to catch any remaining issues
    return json.loads(json.dumps(cleaned, default=str))


# ─── Data Classes ─────────────────────────────────────────────────────────────

@dataclass
class ColumnProfile:
    name: str
    dtype: str
    null_count: int
    null_pct: float
    unique_count: int
    sample_values: List[Any] = field(default_factory=list)
    mean: Optional[float] = None
    median: Optional[float] = None
    std: Optional[float] = None
    min_val: Optional[float] = None
    max_val: Optional[float] = None
    q25: Optional[float] = None
    q75: Optional[float] = None
    skewness: Optional[float] = None
    top_values: Optional[Dict] = None
    min_date: Optional[str] = None
    max_date: Optional[str] = None
    date_range_days: Optional[int] = None


@dataclass
class DataQualityReport:
    total_rows: int
    total_columns: int
    missing_values_total: int
    missing_values_pct: float
    duplicate_rows: int
    duplicate_rows_pct: float
    quality_score: float
    issues: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)


# ─── Data Processor ──────────────────────────────────────────────────────────

class DataProcessor:
    """Load and clean raw uploaded files."""

    SUPPORTED_ENCODINGS = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1', 'utf-8-sig']

    def load_file(self, file_path: str, file_type: str) -> pd.DataFrame:
        """
        Robust file loading with magic-byte sniffing for Excel files.

        Excel:
          1. Read magic bytes → detect true format
          2. ZIP header (PK) → openpyxl  (.xlsx / modern)
          3. OLE2 header     → xlrd      (.xls  / Excel 97-2003)
          4. Blind fallback through both engines
          5. Last resort: try CSV reader

        CSV: try encodings in order until one succeeds.
        """
        ext = (file_type or '').lower().strip('.')
        if not ext:
            ext = os.path.splitext(file_path)[1].lstrip('.').lower() or 'csv'

        if ext in ('xlsx', 'xls', 'xlsm', 'xlsb'):
            with open(file_path, 'rb') as fh:
                magic = fh.read(8)

            is_zip  = magic[:4] == b'PK\x03\x04'
            is_ole2 = magic[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'

            if is_zip:
                try:
                    df = pd.read_excel(file_path, engine='openpyxl')
                    logger.info(f"xlsx (openpyxl): {df.shape}")
                    return df
                except Exception as e:
                    logger.warning(f"openpyxl failed: {e}")

            if is_ole2:
                try:
                    df = pd.read_excel(file_path, engine='xlrd')
                    logger.info(f"xls (xlrd): {df.shape}")
                    return df
                except Exception as e:
                    logger.warning(f"xlrd failed: {e}")

            for eng in ('openpyxl', 'xlrd'):
                try:
                    df = pd.read_excel(file_path, engine=eng)
                    logger.info(f"Excel ({eng} blind): {df.shape}")
                    return df
                except Exception:
                    continue

            # Some "xlsx" exports are actually CSV
            for enc in self.SUPPORTED_ENCODINGS:
                try:
                    df = pd.read_csv(file_path, encoding=enc, low_memory=False)
                    logger.info(f"Excel-named CSV ({enc}): {df.shape}")
                    return df
                except Exception:
                    continue

            raise ValueError(
                "Could not read this Excel file. It may be corrupted or password-protected. "
                "Try re-saving as .xlsx from Excel or export as .csv."
            )

        # CSV / TSV
        for enc in self.SUPPORTED_ENCODINGS:
            try:
                # Try tab separator if comma doesn't produce multiple columns
                df = pd.read_csv(file_path, encoding=enc, low_memory=False, sep=None, engine='python')
                logger.info(f"CSV ({enc}, auto-sep): {df.shape}")
                return df
            except Exception:
                continue

        raise ValueError("Could not decode file with any supported encoding.")

    def clean(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict]:
        """Clean the dataframe and return (cleaned_df, report)."""
        report: Dict = {
            'original_shape': list(df.shape),
            'steps_applied': [],
            'columns_dropped': [],
            'rows_dropped': 0,
        }

        orig_rows = len(df)
        orig_cols = len(df.columns)

        # 1. Normalize column names
        df.columns = (
            df.columns.astype(str)
            .str.strip()
            .str.lower()
            .str.replace(r'[\s\-/\\()]+', '_', regex=True)
            .str.replace(r'[^\w]', '', regex=True)
            .str.strip('_')
        )
        report['steps_applied'].append('Normalized column names')

        # 2. Strip whitespace from string columns
        str_cols = df.select_dtypes(include='object').columns
        for c in str_cols:
            try:
                df[c] = df[c].astype(str).str.strip().replace({'nan': np.nan, 'None': np.nan, '': np.nan})
            except Exception:
                pass
        report['steps_applied'].append('Stripped whitespace from string columns')

        # 3. Replace common null markers
        null_markers = ['N/A', 'n/a', 'NA', 'null', 'NULL', 'None', '#N/A', '-', '--', '?', 'missing']
        df.replace(null_markers, np.nan, inplace=True)
        report['steps_applied'].append('Replaced null markers with NaN')

        # 4. Drop completely empty columns and rows
        before_cols = len(df.columns)
        df.dropna(axis=1, how='all', inplace=True)
        dropped_cols = before_cols - len(df.columns)
        if dropped_cols:
            report['columns_dropped'].append(f'{dropped_cols} fully-empty columns removed')

        before_rows = len(df)
        df.dropna(axis=0, how='all', inplace=True)
        report['rows_dropped'] = before_rows - len(df)

        # 5. Auto-detect date columns
        for col in df.select_dtypes(include='object').columns:
            if self._looks_like_date(df[col]):
                try:
                    df[col] = pd.to_datetime(df[col], errors='coerce')
                    report['steps_applied'].append(f'Converted "{col}" to datetime')
                except Exception:
                    pass

        # 6. Auto-detect numeric columns stored as strings
        for col in df.select_dtypes(include='object').columns:
            try:
                cleaned = df[col].astype(str).str.replace(r'[,$€£₹%\s]', '', regex=True)
                numeric = pd.to_numeric(cleaned, errors='coerce')
                if numeric.notna().mean() > 0.7:
                    df[col] = numeric
                    report['steps_applied'].append(f'Converted "{col}" to numeric')
            except Exception:
                pass

        report['final_shape'] = list(df.shape)
        return df, report

    def _looks_like_date(self, series: pd.Series, sample_size: int = 50) -> bool:
        sample = series.dropna().head(sample_size).astype(str)
        if len(sample) == 0:
            return False
        return (
            sample.str.match(r'^\d{4}[-/]\d{2}').any() or
            sample.str.match(r'^\d{2}[-/]\d{2}[-/]\d{4}').any() or
            sample.str.match(r'^[A-Za-z]{3}\s+\d{1,2}').any()
        )


# ─── Data Profiler ────────────────────────────────────────────────────────────

class DataProfiler:
    """Generate per-column statistics and a data quality score."""

    def profile_dataset(self, df: pd.DataFrame) -> Dict:
        """Full dataset profile — JSON-safe output."""
        columns_profile = []
        for col in df.columns:
            p = self._profile_column(df[col])
            columns_profile.append(safe_serialize(p.__dict__))

        quality = self._compute_quality(df)

        # Correlation matrix
        correlation_matrix: Dict = {}
        try:
            numeric_df = df.select_dtypes(include=[np.number]).dropna(axis=1, how='all')
            if len(numeric_df.columns) >= 2:
                corr = numeric_df.corr().round(3).fillna(0)
                correlation_matrix = safe_serialize(corr.to_dict())
        except Exception as e:
            logger.warning(f"Correlation matrix failed: {e}")

        return safe_serialize({
            'columns': columns_profile,
            'quality': quality.__dict__,
            'correlation_matrix': correlation_matrix,
            'dtypes_summary': df.dtypes.astype(str).to_dict(),
            'shape': {'rows': len(df), 'columns': len(df.columns)},
        })

    def _profile_column(self, series: pd.Series) -> ColumnProfile:
        """Profile a single column — all values coerced to JSON-safe types."""
        null_count = int(series.isna().sum())
        total = len(series)
        non_null = series.dropna()

        # Safe sample values (convert Timestamps etc.)
        raw_samples = non_null.head(5).tolist()
        safe_samples = []
        for s in raw_samples:
            try:
                safe_samples.append(_coerce(s))
            except Exception:
                safe_samples.append(str(s))

        profile = ColumnProfile(
            name=str(series.name),
            dtype=str(series.dtype),
            null_count=null_count,
            null_pct=round(null_count / max(total, 1) * 100, 2),
            unique_count=int(series.nunique()),
            sample_values=safe_samples,
        )

        if pd.api.types.is_numeric_dtype(series) and len(non_null) > 0:
            desc = non_null.describe()
            def safe_float(val, default=0.0):
                try:
                    v = float(val)
                    return None if (math.isnan(v) or math.isinf(v)) else round(v, 4)
                except Exception:
                    return default

            profile.mean    = safe_float(desc.get('mean'))
            profile.median  = safe_float(non_null.median())
            profile.std     = safe_float(desc.get('std'))
            profile.min_val = safe_float(desc.get('min'))
            profile.max_val = safe_float(desc.get('max'))
            profile.q25     = safe_float(desc.get('25%'))
            profile.q75     = safe_float(desc.get('75%'))
            try:
                profile.skewness = safe_float(non_null.skew())
            except Exception:
                pass

        elif pd.api.types.is_datetime64_any_dtype(series) and len(non_null) > 0:
            try:
                profile.min_date = str(non_null.min())
                profile.max_date = str(non_null.max())
                delta = non_null.max() - non_null.min()
                profile.date_range_days = int(delta.days) if hasattr(delta, 'days') else 0
            except Exception:
                pass

        else:
            try:
                vc = series.value_counts(dropna=True).head(10)
                profile.top_values = {str(k): int(v) for k, v in vc.items()}
            except Exception:
                profile.top_values = {}

        return profile

    def _compute_quality(self, df: pd.DataFrame) -> DataQualityReport:
        total_cells = df.size
        missing_total = int(df.isna().sum().sum())
        missing_pct = round(missing_total / max(total_cells, 1) * 100, 2)

        dup_rows = int(df.duplicated().sum())
        dup_pct = round(dup_rows / max(len(df), 1) * 100, 2)

        issues: List[str] = []
        recs: List[str] = []
        score = 100.0

        if missing_pct > 5:
            score -= min(30, missing_pct * 0.6)
            issues.append(f"{missing_pct:.1f}% of values are missing")
            recs.append("Consider imputing missing values or dropping low-quality columns.")

        if dup_pct > 1:
            score -= min(20, dup_pct * 2)
            issues.append(f"{dup_rows} duplicate rows detected ({dup_pct:.1f}%)")
            recs.append("Remove duplicate rows to improve metric accuracy.")

        high_null_cols = [c for c in df.columns if df[c].isna().mean() > 0.9]
        if high_null_cols:
            score -= 10
            issues.append(f"Columns with >90% nulls: {', '.join(high_null_cols[:5])}")
            recs.append(f"Consider dropping near-empty columns.")

        # Single-value columns (no variance)
        single_val_cols = [c for c in df.columns if df[c].nunique() <= 1]
        if single_val_cols:
            score -= 5
            issues.append(f"Constant columns (zero variance): {', '.join(single_val_cols[:3])}")

        score = max(0.0, round(score, 1))

        return DataQualityReport(
            total_rows=len(df),
            total_columns=len(df.columns),
            missing_values_total=missing_total,
            missing_values_pct=missing_pct,
            duplicate_rows=dup_rows,
            duplicate_rows_pct=dup_pct,
            quality_score=score,
            issues=issues,
            recommendations=recs,
        )


# ─── Insight Generator ────────────────────────────────────────────────────────

class InsightGenerator:
    """Auto-generate readable business insights from a processed DataFrame."""

    def generate(self, df: pd.DataFrame, column_roles: Dict) -> List[Dict]:
        """Return list of insight dicts. Never raises — failures return empty list."""
        insights: List[Dict] = []
        try:
            insights += self._overview_insight(df)
        except Exception as e:
            logger.debug(f"Overview insight failed: {e}")
        try:
            insights += self._quality_insight(df)
        except Exception as e:
            logger.debug(f"Quality insight failed: {e}")
        try:
            if column_roles.get('revenue') and column_roles.get('date'):
                insights += self._revenue_insights(df, column_roles)
        except Exception as e:
            logger.debug(f"Revenue insights failed: {e}")
        try:
            if column_roles.get('category') and column_roles.get('revenue'):
                insights += self._category_insights(df, column_roles)
        except Exception as e:
            logger.debug(f"Category insights failed: {e}")
        try:
            if column_roles.get('product') and column_roles.get('revenue'):
                insights += self._product_insights(df, column_roles)
        except Exception as e:
            logger.debug(f"Product insights failed: {e}")
        try:
            insights += self._correlation_insights(df)
        except Exception as e:
            logger.debug(f"Correlation insights failed: {e}")
        try:
            insights += self._outlier_insights(df)
        except Exception as e:
            logger.debug(f"Outlier insights failed: {e}")
        try:
            insights += self._distribution_insights(df)
        except Exception as e:
            logger.debug(f"Distribution insights failed: {e}")

        # Deduplicate by title, sort by priority
        seen = set()
        unique = []
        for ins in insights:
            if ins['title'] not in seen:
                seen.add(ins['title'])
                unique.append(ins)
        return unique[:12]  # Cap at 12 insights

    def _make(self, type_: str, title: str, body: str, value=None,
               trend: str = '', color: str = 'secondary', icon: str = 'info',
               priority: int = 0) -> Dict:
        return {
            'type': type_, 'title': title, 'body': body,
            'value': float(value) if value is not None else None,
            'trend': trend, 'color': color, 'icon': icon, 'priority': priority,
        }

    def _overview_insight(self, df: pd.DataFrame) -> List[Dict]:
        rows, cols = df.shape
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        date_cols = df.select_dtypes(include='datetime').columns.tolist()
        return [self._make(
            'overview', 'Dataset Overview',
            f"This dataset contains {rows:,} records across {cols} columns. "
            f"{len(numeric_cols)} numeric column(s) and {len(date_cols)} date column(s) detected.",
            value=rows, icon='table', color='primary', priority=10,
        )]

    def _quality_insight(self, df: pd.DataFrame) -> List[Dict]:
        missing_pct = df.isna().mean().mean() * 100
        dup_pct = df.duplicated().mean() * 100
        if missing_pct < 1 and dup_pct < 1:
            return [self._make('quality', 'Excellent Data Quality',
                "Dataset has minimal missing values and no significant duplicates. Ready for analysis.",
                icon='shield-check', color='success', priority=5)]
        issues = []
        if missing_pct > 1:
            issues.append(f"{missing_pct:.1f}% missing values")
        if dup_pct > 1:
            issues.append(f"{dup_pct:.1f}% duplicate rows")
        return [self._make('quality', 'Data Quality Issues Found',
            f"Issues detected: {'; '.join(issues)}. Consider cleaning before analysis.",
            icon='warning', color='warning', trend='warning', priority=7)]

    def _revenue_insights(self, df: pd.DataFrame, roles: Dict) -> List[Dict]:
        insights = []
        rev_col = roles['revenue']
        date_col = roles['date']
        rev = df[rev_col].dropna()
        total = float(rev.sum())
        avg = float(rev.mean())

        insights.append(self._make(
            'revenue', 'Total Revenue',
            f"Total revenue across all records is {total:,.2f}, "
            f"with an average of {avg:,.2f} per transaction.",
            value=total, trend='up', icon='currency-dollar', color='success', priority=9,
        ))

        # MoM growth
        try:
            temp = df[[date_col, rev_col]].copy()
            temp[date_col] = pd.to_datetime(temp[date_col], errors='coerce')
            temp = temp.dropna(subset=[date_col, rev_col])
            temp['month'] = temp[date_col].dt.to_period('M')
            monthly = temp.groupby('month')[rev_col].sum()
            if len(monthly) >= 2:
                last = float(monthly.iloc[-1])
                prev = float(monthly.iloc[-2])
                if prev > 0:
                    growth = (last - prev) / prev * 100
                    trend = 'up' if growth > 0 else 'down'
                    color = 'success' if growth > 0 else 'danger'
                    insights.append(self._make(
                        'growth', 'Month-over-Month Growth',
                        f"Revenue changed by {growth:+.1f}% from {monthly.index[-2]} to {monthly.index[-1]}.",
                        value=round(growth, 2), trend=trend, icon='trend-up', color=color, priority=8,
                    ))
        except Exception:
            pass

        return insights

    def _category_insights(self, df: pd.DataFrame, roles: Dict) -> List[Dict]:
        cat_col = roles['category']
        rev_col = roles['revenue']
        grouped = df.groupby(cat_col)[rev_col].sum().sort_values(ascending=False)
        top_cat = grouped.index[0]
        top_val = float(grouped.iloc[0])
        share = top_val / grouped.sum() * 100
        return [self._make(
            'category', f'Top Category: {top_cat}',
            f'"{top_cat}" generates the most revenue at {top_val:,.2f} ({share:.1f}% of total). '
            f'{len(grouped)} categories analyzed.',
            value=top_val, trend='up', icon='star', color='info', priority=6,
        )]

    def _product_insights(self, df: pd.DataFrame, roles: Dict) -> List[Dict]:
        prod_col = roles['product']
        rev_col = roles['revenue']
        top = df.groupby(prod_col)[rev_col].sum().nlargest(1)
        prod_name = str(top.index[0])
        prod_val = float(top.iloc[0])
        return [self._make(
            'product', f'Best Seller: {prod_name[:40]}',
            f'Top product by revenue is "{prod_name}" with {prod_val:,.2f} in total sales.',
            value=prod_val, trend='up', icon='package', color='purple', priority=5,
        )]

    def _correlation_insights(self, df: pd.DataFrame) -> List[Dict]:
        insights = []
        numeric = df.select_dtypes(include=[np.number])
        if len(numeric.columns) < 2:
            return insights
        try:
            corr = numeric.corr().abs().fillna(0)
            np.fill_diagonal(corr.values, 0)
            max_corr = corr.max().max()
            if max_corr > 0.7:
                idx = corr.stack().idxmax()
                insights.append(self._make(
                    'correlation', 'Strong Correlation Detected',
                    f'Columns "{idx[0]}" and "{idx[1]}" show a strong correlation '
                    f'(r = {max_corr:.2f}). These variables may be related.',
                    value=round(float(max_corr), 2), icon='arrows-left-right', color='info', priority=4,
                ))
        except Exception:
            pass
        return insights

    def _outlier_insights(self, df: pd.DataFrame) -> List[Dict]:
        insights = []
        for col in df.select_dtypes(include=[np.number]).columns[:5]:
            try:
                col_data = df[col].dropna()
                if len(col_data) < 10:
                    continue
                q1, q3 = col_data.quantile(0.25), col_data.quantile(0.75)
                iqr = q3 - q1
                if iqr == 0:
                    continue
                outliers = col_data[(col_data < q1 - 1.5 * iqr) | (col_data > q3 + 1.5 * iqr)]
                pct = len(outliers) / len(col_data) * 100
                if pct > 2:
                    insights.append(self._make(
                        'outlier', f'Outliers in "{col}"',
                        f'{len(outliers)} outliers detected in column "{col}" ({pct:.1f}% of values). '
                        f'Range: {float(col_data.min()):,.2f} – {float(col_data.max()):,.2f}.',
                        value=round(pct, 2), trend='warning', icon='warning-circle', color='warning', priority=3,
                    ))
            except Exception:
                continue
        return insights

    def _distribution_insights(self, df: pd.DataFrame) -> List[Dict]:
        insights = []
        for col in df.select_dtypes(include=[np.number]).columns[:3]:
            try:
                skew = float(df[col].skew())
                if math.isnan(skew) or math.isinf(skew):
                    continue
                if abs(skew) > 1.5:
                    direction = 'right (positively)' if skew > 0 else 'left (negatively)'
                    insights.append(self._make(
                        'distribution', f'Skewed Distribution: "{col}"',
                        f'Column "{col}" has a {direction} skewed distribution (skewness = {skew:.2f}). '
                        f'Consider log transformation for regression models.',
                        icon='chart-bar', color='secondary', priority=2,
                    ))
            except Exception:
                continue
        return insights


# ─── Chart Data Builder ───────────────────────────────────────────────────────

class ChartDataBuilder:
    """
    Build chart-ready dicts for Chart.js and Plotly.
    Every method returns a JSON-safe dict or {} on failure.
    """

    COLORS = [
        '#6366f1', '#f43f5e', '#06b6d4', '#10b981', '#f59e0b',
        '#8b5cf6', '#ec4899', '#14b8a6', '#f97316', '#84cc16',
    ]

    def revenue_trend_chart(self, df: pd.DataFrame, date_col: str, revenue_col: str) -> Dict:
        try:
            temp = df[[date_col, revenue_col]].copy()
            temp[date_col] = pd.to_datetime(temp[date_col], errors='coerce')
            temp = temp.dropna(subset=[date_col, revenue_col])
            if temp.empty:
                return {}
            temp['period'] = temp[date_col].dt.to_period('M').astype(str)
            monthly = temp.groupby('period')[revenue_col].sum().reset_index()
            monthly = monthly.sort_values('period')
            ma3 = monthly[revenue_col].rolling(3, min_periods=1).mean().round(2)
            return safe_serialize({
                'labels': monthly['period'].tolist(),
                'datasets': [
                    {
                        'label': 'Monthly Revenue',
                        'data': monthly[revenue_col].round(2).tolist(),
                        'type': 'bar',
                        'backgroundColor': 'rgba(99,102,241,0.6)',
                        'borderColor': 'rgba(99,102,241,1)',
                        'borderWidth': 1,
                    },
                    {
                        'label': '3-Month Moving Avg',
                        'data': ma3.tolist(),
                        'type': 'line',
                        'borderColor': 'rgba(244,63,94,1)',
                        'backgroundColor': 'transparent',
                        'borderWidth': 2,
                        'pointRadius': 3,
                        'tension': 0.4,
                    },
                ],
                'chart_type': 'bar',
            })
        except Exception as e:
            logger.error(f"revenue_trend_chart: {e}")
            return {}

    def category_distribution_chart(self, df: pd.DataFrame, category_col: str, revenue_col: str) -> Dict:
        try:
            grouped = df.groupby(category_col)[revenue_col].sum().sort_values(ascending=False).head(10)
            if grouped.empty:
                return {}
            return safe_serialize({
                'labels': [str(l) for l in grouped.index.tolist()],
                'datasets': [{
                    'data': grouped.round(2).tolist(),
                    'backgroundColor': self.COLORS[:len(grouped)],
                    'borderWidth': 2,
                    'borderColor': '#1e1e2e',
                }],
                'chart_type': 'doughnut',
            })
        except Exception as e:
            logger.error(f"category_distribution_chart: {e}")
            return {}

    def top_products_chart(self, df: pd.DataFrame, product_col: str, revenue_col: str) -> Dict:
        try:
            top = df.groupby(product_col)[revenue_col].sum().sort_values(ascending=True).tail(10)
            if top.empty:
                return {}
            return safe_serialize({
                'labels': [str(l) for l in top.index.tolist()],
                'datasets': [{
                    'label': 'Revenue',
                    'data': top.round(2).tolist(),
                    'backgroundColor': 'rgba(99,102,241,0.8)',
                    'borderColor': 'rgba(99,102,241,1)',
                    'borderWidth': 1,
                }],
                'chart_type': 'bar',
                'options': {'indexAxis': 'y'},
            })
        except Exception as e:
            logger.error(f"top_products_chart: {e}")
            return {}

    def sales_heatmap_chart(self, df: pd.DataFrame, date_col: str, revenue_col: str) -> Dict:
        try:
            temp = df[[date_col, revenue_col]].copy()
            temp[date_col] = pd.to_datetime(temp[date_col], errors='coerce')
            temp = temp.dropna(subset=[date_col, revenue_col])
            if temp.empty:
                return {}
            temp['dow'] = temp[date_col].dt.dayofweek
            temp['month'] = temp[date_col].dt.month
            pivot = temp.pivot_table(
                values=revenue_col, index='dow', columns='month',
                aggfunc='sum', fill_value=0,
            )
            days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
            months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
            return safe_serialize({
                'z': pivot.values.round(2).tolist(),
                'x': [months[int(m)-1] for m in pivot.columns.tolist()],
                'y': [days[int(d)] for d in pivot.index.tolist()],
                'chart_type': 'heatmap',
            })
        except Exception as e:
            logger.error(f"sales_heatmap_chart: {e}")
            return {}

    def customer_segmentation_chart(self, df: pd.DataFrame, customer_col: str, revenue_col: str) -> Dict:
        try:
            cr = df.groupby(customer_col)[revenue_col].sum().reset_index()
            cr.columns = ['customer', 'total_revenue']
            if len(cr) < 5:
                return {}
            labels = ['Lost', 'At Risk', 'Potential', 'Loyal', 'Champions']
            cr['segment'] = pd.qcut(cr['total_revenue'], q=min(5, len(cr)), labels=labels[:min(5, len(cr))], duplicates='drop')
            counts = cr['segment'].value_counts()
            colors = ['#ef4444', '#f97316', '#f59e0b', '#22c55e', '#6366f1']
            return safe_serialize({
                'labels': [str(l) for l in counts.index.tolist()],
                'datasets': [{
                    'data': counts.values.tolist(),
                    'backgroundColor': colors[:len(counts)],
                    'borderWidth': 2,
                    'borderColor': '#1e1e2e',
                }],
                'chart_type': 'pie',
            })
        except Exception as e:
            logger.error(f"customer_segmentation_chart: {e}")
            return {}

    def correlation_heatmap(self, df: pd.DataFrame) -> Dict:
        try:
            numeric = df.select_dtypes(include=[np.number]).dropna(axis=1, how='all')
            if len(numeric.columns) < 2:
                return {}
            corr = numeric.corr().round(3).fillna(0)
            return safe_serialize({
                'z': corr.values.tolist(),
                'x': corr.columns.tolist(),
                'y': corr.index.tolist(),
                'chart_type': 'correlation',
            })
        except Exception as e:
            logger.error(f"correlation_heatmap: {e}")
            return {}

    def histogram_chart(self, df: pd.DataFrame, col: str, bins: int = 20) -> Dict:
        """Distribution histogram for a numeric column."""
        try:
            data = df[col].dropna()
            if len(data) == 0:
                return {}
            counts, edges = np.histogram(data, bins=min(bins, len(data.unique())))
            labels = [f"{edges[i]:.1f}–{edges[i+1]:.1f}" for i in range(len(edges)-1)]
            return safe_serialize({
                'labels': labels,
                'datasets': [{
                    'label': col,
                    'data': counts.tolist(),
                    'backgroundColor': 'rgba(99,102,241,0.6)',
                    'borderColor': 'rgba(99,102,241,1)',
                    'borderWidth': 1,
                }],
                'chart_type': 'bar',
                'column': col,
            })
        except Exception as e:
            logger.error(f"histogram_chart: {e}")
            return {}

    def scatter_chart(self, df: pd.DataFrame, x_col: str, y_col: str) -> Dict:
        """Scatter plot between two numeric columns."""
        try:
            temp = df[[x_col, y_col]].dropna().head(1000)  # Cap for performance
            if len(temp) < 2:
                return {}
            return safe_serialize({
                'datasets': [{
                    'label': f'{x_col} vs {y_col}',
                    'data': [{'x': float(r[x_col]), 'y': float(r[y_col])} for _, r in temp.iterrows()],
                    'backgroundColor': 'rgba(99,102,241,0.5)',
                    'pointRadius': 4,
                }],
                'chart_type': 'scatter',
                'x_label': x_col,
                'y_label': y_col,
            })
        except Exception as e:
            logger.error(f"scatter_chart: {e}")
            return {}

    def missing_values_chart(self, df: pd.DataFrame) -> Dict:
        """Bar chart of missing value percentages per column."""
        try:
            missing = (df.isna().mean() * 100).round(2).sort_values(ascending=False)
            missing = missing[missing > 0].head(15)
            if missing.empty:
                return {'labels': [], 'datasets': [], 'chart_type': 'bar', 'no_missing': True}
            colors = ['#ef4444' if v > 20 else '#f59e0b' if v > 5 else '#22c55e' for v in missing.values]
            return safe_serialize({
                'labels': missing.index.tolist(),
                'datasets': [{
                    'label': 'Missing %',
                    'data': missing.tolist(),
                    'backgroundColor': colors,
                    'borderWidth': 1,
                }],
                'chart_type': 'bar',
            })
        except Exception as e:
            logger.error(f"missing_values_chart: {e}")
            return {}


# ─── Analytics Orchestrator ───────────────────────────────────────────────────

class AnalyticsOrchestrator:
    """Coordinate the full analytics pipeline for a dataset."""

    def __init__(self):
        self.processor = DataProcessor()
        self.profiler  = DataProfiler()
        self.ig        = InsightGenerator()
        self.charts    = ChartDataBuilder()

    def run_full_analysis(self, dataset) -> Dict:
        logger.info(f"Starting analysis: {dataset.id}")
        results = {
            'dataset_id': str(dataset.id),
            'status': 'processing',
            'profile': {}, 'cleaning_report': {},
            'charts': {}, 'insights': [],
            'column_roles': {}, 'errors': [],
        }

        try:
            # 1. Detect file type from filename if model field is empty
            file_path = dataset.file.path
            file_type = (dataset.file_type or '').strip()
            if not file_type:
                file_type = os.path.splitext(file_path)[1].lstrip('.').lower() or 'csv'

            # 2. Load
            df_raw = self.processor.load_file(file_path, file_type)
            logger.info(f"Loaded: {df_raw.shape}")

            # 3. Clean
            df, cleaning_report = self.processor.clean(df_raw)
            results['cleaning_report'] = cleaning_report

            # 4. Update dataset metadata
            dataset.row_count    = len(df)
            dataset.column_count = len(df.columns)

            # 5. Profile
            profile = self.profiler.profile_dataset(df)
            results['profile'] = profile

            # 6. Auto-detect column roles
            column_roles = self._auto_detect_roles(df, dataset)
            results['column_roles'] = column_roles

            # 7. Build charts (each wrapped independently)
            charts: Dict = {}
            charts['missing_values'] = self.charts.missing_values_chart(df)
            charts['correlation']    = self.charts.correlation_heatmap(df)

            if column_roles.get('date') and column_roles.get('revenue'):
                charts['revenue_trend']  = self.charts.revenue_trend_chart(df, column_roles['date'], column_roles['revenue'])
                charts['sales_heatmap']  = self.charts.sales_heatmap_chart(df, column_roles['date'], column_roles['revenue'])

            if column_roles.get('category') and column_roles.get('revenue'):
                charts['category_distribution'] = self.charts.category_distribution_chart(df, column_roles['category'], column_roles['revenue'])

            if column_roles.get('product') and column_roles.get('revenue'):
                charts['top_products'] = self.charts.top_products_chart(df, column_roles['product'], column_roles['revenue'])

            if column_roles.get('customer') and column_roles.get('revenue'):
                charts['customer_segmentation'] = self.charts.customer_segmentation_chart(df, column_roles['customer'], column_roles['revenue'])

            # Histograms for first 3 numeric columns
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            for i, col in enumerate(numeric_cols[:3]):
                charts[f'histogram_{i}'] = self.charts.histogram_chart(df, col)

            results['charts'] = safe_serialize(charts)

            # 8. Insights
            results['insights'] = self.ig.generate(df, column_roles)

            # 9. Quality score back to dataset
            quality = profile.get('quality', {})
            dataset.data_quality_score   = quality.get('quality_score', 0)
            dataset.missing_values_count = quality.get('missing_values_total', 0)
            dataset.duplicate_rows_count = quality.get('duplicate_rows', 0)
            dataset.columns_metadata     = {'columns': profile.get('columns', [])}

            # 10. Sample data (first 5 rows, JSON-safe)
            try:
                sample = df.head(5).copy()
                for col in sample.select_dtypes(include='datetime').columns:
                    sample[col] = sample[col].astype(str)
                dataset.sample_data = safe_serialize(sample.to_dict(orient='records'))
            except Exception:
                dataset.sample_data = []

            dataset.save()

            # 11. AI-powered executive report (non-blocking — failures don't crash pipeline)
            try:
                from analytics.ai_engine import AIInsightEngine
                ai_engine = AIInsightEngine()
                ai_report = ai_engine.generate_full_report(
                    profile=profile,
                    column_roles=column_roles,
                    dataset_name=dataset.name,
                    row_count=len(df),
                )
                results['ai_report'] = ai_report
                logger.info(f"AI report generated (ai_available={ai_report.get('ai_available', False)})")
            except Exception as ai_err:
                logger.warning(f"AI report skipped: {ai_err}")
                results['ai_report'] = {}

            results['status'] = 'completed'
            logger.info(f"Analysis complete: {dataset.id}")

        except Exception as e:
            logger.exception(f"Analysis failed for {dataset.id}: {e}")
            results['status'] = 'failed'
            results['errors'].append(str(e))

        return results

    def _auto_detect_roles(self, df: pd.DataFrame, dataset) -> Dict:
        """Detect which columns map to business roles."""
        roles: Dict = {}

        # Use confirmed mappings first
        try:
            from datasets.models import DatasetColumnMapping
            for m in DatasetColumnMapping.objects.filter(dataset=dataset, is_confirmed=True):
                if m.column_name in df.columns:
                    roles[m.role] = m.column_name
        except Exception:
            pass

        col_lower = {c.lower(): c for c in df.columns}

        def _find(keywords):
            for kw in keywords:
                for lc, orig in col_lower.items():
                    if kw in lc:
                        return orig
            return None

        if 'date' not in roles:
            # Try datetime dtype first, then keyword search
            date_cols = df.select_dtypes(include='datetime').columns.tolist()
            if date_cols:
                roles['date'] = date_cols[0]
            else:
                found = _find(['date', 'time', 'day', 'month', 'year', 'period', 'order_date', 'created'])
                if found:
                    roles['date'] = found

        for role, keywords in [
            ('revenue',  ['revenue', 'sales', 'amount', 'total', 'price', 'income', 'gmv', 'value']),
            ('category', ['category', 'segment', 'type', 'class', 'dept', 'group', 'division']),
            ('product',  ['product', 'item', 'sku', 'name', 'description', 'title']),
            ('customer', ['customer', 'client', 'user', 'buyer', 'account', 'member']),
            ('quantity', ['quantity', 'qty', 'units', 'count', 'volume', 'number']),
            ('region',   ['region', 'country', 'state', 'city', 'location', 'area', 'territory']),
        ]:
            if role not in roles:
                found = _find(keywords)
                if found:
                    roles[role] = found

        # For revenue, prefer numeric columns
        if 'revenue' in roles:
            rev_col = roles['revenue']
            if not pd.api.types.is_numeric_dtype(df[rev_col]):
                # Try to find a better numeric column
                for kw in ['revenue', 'sales', 'amount', 'total']:
                    for col in df.select_dtypes(include=[np.number]).columns:
                        if kw in col.lower():
                            roles['revenue'] = col
                            break

        return roles
