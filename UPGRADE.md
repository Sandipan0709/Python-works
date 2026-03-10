# DataPulse AI Analytics Platform — Upgrade Guide

> Complete transformation of SaaS Analytics Dashboard into a production AI analytics platform.

---

## What Was Changed

### 🔧 Fixed: OpenAI Integration (Task 1)

**Problem:** `analytics/ai_engine.py` used raw `urllib` with a function confusingly named `_call_claude` that called the OpenAI API. It had no retry logic, no proper error handling, and wasn't using the official SDK.

**Fix:** Complete rewrite of `ai_engine.py` with:
- **Official `openai` Python SDK** (v1.x) via `openai.OpenAI(api_key=...)` 
- **Singleton client** — initialized once, reused across all requests
- **Automatic retry** — exponential backoff (1s → 2s → 4s), 3 attempts
- **DB logging** — every API call logged to `AIRequestLog` for cost tracking
- **Graceful degradation** — all functions return rule-based fallbacks if API unavailable
- **Forced JSON output** — uses `response_format={"type": "json_object"}` for reliable parsing

### 🧠 New: Centralized AI Functions (Task 1)

Four clean public functions in `analytics/ai_engine.py`:

```python
from analytics.ai_engine import (
    generate_dataset_insights,   # Executive report from dataset profile
    explain_forecast,            # Plain-language forecast explanation
    detect_anomalies,            # Statistical + AI anomaly detection
    answer_data_question,        # Natural language Q&A
)
```

### 💬 New: AI Data Analyst — Chat With Data (Task 2)

**Endpoint:** `POST /api/v1/analytics/ai-query/`

```json
Request:
{
  "dataset_id": "uuid-here",
  "question": "Why did revenue drop in March?",
  "execute": true
}

Response:
{
  "answer_text": "Revenue dropped 18% in March due to...",
  "chart": { "chart_type": "line", "labels": [...], "datasets": [...] },
  "follow_up_questions": ["Which region was most affected?", ...],
  "ai_available": true
}
```

### 📊 New: Auto Executive Report (Task 3)

**Endpoint:** `GET /api/v1/analytics/<dataset_id>/report/`

Automatically generated after analytics run. Contains:
- Executive summary
- Data narrative (business story of the data)
- Key findings (5-8 specific insights with impact levels)
- Recommendations (3-5 actionable items with priorities)
- Risk factors (2-4 data/business risks)
- KPI candidates (auto-detected metric columns)
- One-line verdict

### 📈 New: Forecast Explanation (Task 4)

**Endpoint:** `POST /api/v1/analytics/<dataset_id>/forecast-explanation/`

Converts raw forecast numbers into business narrative:
> *"Sales are predicted to grow 18% next quarter, driven by seasonal demand and improved Q2 marketing performance. The forecast carries moderate confidence with R²=0.87."*

### 🚨 New: Smart Anomaly Detection (Task 5)

**Endpoint:** `GET /api/v1/analytics/<dataset_id>/anomalies/`

- **Statistical detection:** Z-score (threshold 4σ), extreme skewness (>3), excessive nulls (>30%)
- **AI explanation:** Root cause hypotheses, business impact, recommended actions
- **Severity levels:** critical / high / medium / low / none

### 🗣️ New: Natural Language Analytics (Task 6)

**Endpoint:** `POST /api/v1/analytics/nl-query/`

```json
{ "dataset_id": "...", "query": "Show revenue growth for last 6 months" }
```

Converts text → pandas operation plan → executes → returns chart data.

### 📉 New: Auto Chart Generator (Task 7)

**Endpoint:** `GET /api/v1/analytics/<dataset_id>/chart-suggestions/`

AI analyzes column types and business roles to suggest optimal charts:
- Line chart for time series
- Bar chart for category comparisons  
- Pie/doughnut for market share
- Scatter for correlation analysis

### ⚡ New: Scalability Infrastructure (Task 8)

**Celery:** `config/celery.py` + `analytics/tasks.py`
- 4 background tasks: `run_analytics_for_dataset`, `generate_ai_report_async`, `detect_anomalies_async`, `generate_recommendations_async`
- Tasks degrade gracefully: `.delay()` runs synchronously without Celery installed

**Redis Cache:** Optional. Set `REDIS_URL` in `.env` to enable:
- Cross-process caching (required for multi-worker deployments)
- Cache TTLs: Reports (4h), NL queries (30min), Charts (2h), Anomalies (1h)

**Rate Limiting:** DRF throttling:
- AI endpoints: 30 requests/hour per user
- Analytics endpoints: 60 requests/hour per user

**AI Request Logging:** Every OpenAI call logged to `AIRequestLog`:
- Tokens used, latency, success/failure, error messages

### 🏗️ New: Services Layer (Task 10)

Clean separation of concerns with `analytics/services/`:
- `AIAnalyticsService` — Orchestrates all AI operations + caching
- `AnomalyService` — Statistical detection + AI explanation
- `ReportService` — Full executive report assembly
- `KPIService` — KPI detection + value extraction

### 🏆 New: Premium Features (Task 11)

**Business Recommendation Engine:** `GET /api/v1/analytics/<id>/recommendations/`
- Strategic recommendations with effort/timeframe/category
- Quick wins (immediate, high ROI)
- Strategic initiatives (sustained growth)
- Warning signals to monitor

**Dataset Health Score:** `GET /api/v1/analytics/<id>/health-score/`
- 0-100 score with letter grade (A-F)
- 5 dimensions: completeness, uniqueness, volume, richness, consistency
- Specific issues with fix recommendations

**KPI Auto-Detection:** `GET /api/v1/analytics/<id>/kpi-detection/`
- Detects revenue, quantity, rate, growth, retention, cost metrics
- Uses role detection + naming patterns
- Confidence scoring (high/medium)

**Full Executive Report:** `GET /api/v1/analytics/<id>/executive-report/`
- Unified report combining all AI components

---

## Quick Start

### 1. Install the new dependency

```bash
pip install "openai>=1.30.0"
```

### 2. Configure your OpenAI key

Edit `.env`:
```env
OPENAI_API_KEY=sk-your-key-here
```

### 3. Run new migrations

```bash
python manage.py migrate
```

This creates the `AIRequestLog` table for API call monitoring.

### 4. Start the server

```bash
python manage.py runserver
```

The platform works immediately — AI features activate with the API key, everything falls back to rule-based analysis without it.

### 5. Optional: Enable Celery (for async AI jobs)

```bash
# Install extras
pip install celery redis django-redis

# Add to .env
REDIS_URL=redis://localhost:6379/0

# Start Redis
redis-server

# Start Celery worker
celery -A config worker -l info

# Monitor tasks (optional)
pip install flower
celery -A config flower
```

---

## New API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/analytics/ai-query/` | Ask natural language questions |
| POST | `/api/v1/analytics/nl-query/` | NL to analytics query conversion |
| GET | `/api/v1/analytics/ai-status/` | Check AI availability + usage stats |
| GET | `/api/v1/analytics/<id>/report/` | AI executive report |
| POST | `/api/v1/analytics/<id>/forecast-explanation/` | Explain forecast |
| GET | `/api/v1/analytics/<id>/anomalies/` | Anomaly detection + AI explanation |
| GET | `/api/v1/analytics/<id>/chart-suggestions/` | AI chart recommendations |
| GET | `/api/v1/analytics/<id>/recommendations/` | Business recommendations |
| GET | `/api/v1/analytics/<id>/health-score/` | Dataset health score (0-100) |
| GET | `/api/v1/analytics/<id>/kpi-detection/` | Auto KPI detection |
| GET | `/api/v1/analytics/<id>/executive-report/` | Full unified report |

---

## Files Changed / Created

### Modified
- `analytics/ai_engine.py` — Complete rewrite with proper OpenAI SDK integration
- `analytics/api_views.py` — 11 new AI-powered API endpoints
- `analytics/api_urls.py` — New URL routes for all endpoints
- `analytics/models.py` — Added `AIRequestLog` model
- `analytics/admin.py` — Admin interface for AI monitoring
- `config/settings.py` — Redis cache, Celery, rate limiting
- `requirements.txt` — Added `openai>=1.30.0`
- `.env` — Added `OPENAI_API_KEY` and `REDIS_URL` placeholders

### Created
- `analytics/services/__init__.py` — Services layer
- `analytics/services/ai_service.py` — AI orchestration + caching
- `analytics/services/anomaly_service.py` — Statistical anomaly detection
- `analytics/services/report_service.py` — Executive report assembly
- `analytics/services/kpi_service.py` — KPI detection + metrics
- `analytics/tasks.py` — Celery background tasks
- `analytics/migrations/0003_airequestlog.py` — DB migration
- `config/celery.py` — Celery application configuration

---

## Architecture Overview

```
Request
  ↓
API View (analytics/api_views.py)
  ↓ rate check (AIQueryThrottle)
  ↓ cache check (Django cache)
  ↓
Service Layer (analytics/services/)
  ├── AIAnalyticsService      → orchestration
  ├── AnomalyService          → anomaly detection
  ├── ReportService           → executive reports
  └── KPIService              → KPI extraction
  ↓
AI Engine (analytics/ai_engine.py)
  ├── OpenAIClient            → singleton, retry, logging
  ├── AIInsightEngine         → executive reports
  ├── ForecastExplainer       → forecast narrative
  ├── AnomalyExplainer        → anomaly narrative
  ├── RecommendationEngine    → business recommendations
  ├── ChartSuggester          → chart optimization
  ├── NLQueryEngine           → NL → pandas → results
  ├── compute_dataset_health_score()
  └── detect_kpis()
  ↓
OpenAI GPT-4o (with fallback to rule-based analysis)
```
