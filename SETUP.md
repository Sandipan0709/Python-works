# DataPulse — AI-Powered Analytics Platform

A production-grade SaaS analytics dashboard built with Django, Pandas, and Claude AI.

---

## Quick Start (5 minutes)

### 1. Install Python dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure environment
```bash
# Mac/Linux
cp .env.example .env

# Windows
copy .env.example .env
```

Open `.env` and set your values. At minimum:
- `SECRET_KEY` — generate with `python -c "from django.core.signing import *; print(get_random_string(50))"`
- `OPENAI_API_KEY` — get from https://platform.openai.com/api-keys (optional, but enables AI features)

### 3. Initialize database
```bash
python manage.py migrate
python manage.py createsuperuser
```

### 4. (Optional) Seed demo data
```bash
python manage.py seed_demo
```

### 5. Run the server
```bash
python manage.py runserver
```

Open http://localhost:8000 — you're live.

---

## AI Features Setup

DataPulse has **two modes**:

| Mode | Requirements | Features |
|------|-------------|---------|
| **Standard** | No API key | Rule-based insights, all charts, quality scoring |
| **AI-Enhanced** | `OPENAI_API_KEY` in `.env` | Executive reports, NL queries, trend narratives |

To enable AI:
1. Get a free API key at https://platform.openai.com/api-keys
2. Add to `.env`: `OPENAI_API_KEY=sk-ant-...`
3. Restart the server

---

## Platform Features

### Analytics Dashboard
- Upload CSV, XLSX, or XLS files
- Auto-detect column types, dates, categories
- Quality score (0-100) with issue detection
- Interactive Chart.js and Plotly charts

### AI Analysis Tab
- Executive summary of your dataset
- Key findings with impact ratings (High/Medium/Low)
- Actionable recommendations with priority levels
- Risk factor identification

### Ask Data Tab
- Natural language queries: *"Which region has the highest revenue?"*
- Instant chart generation from plain English
- Follow-up question suggestions

### Forecast Tab
- Time series forecasting with confidence bands
- Linear + exponential smoothing blend
- Seasonality detection
- Works on any date-based revenue data

### Column Explorer
- Interactive chart generation per column
- Histogram, bar, pie, scatter chart types
- Column statistics panel

### Data Quality Report
- Per-column null rate visualization
- Duplicate row detection
- Cleaning steps applied
- Quality improvement recommendations

---

## Project Structure

```
SaaS_Analytics_Dashboard/
├── analytics/           # Core analytics engine + AI
│   ├── engine.py        # DataProcessor, Profiler, ChartBuilder, Orchestrator
│   ├── ai_engine.py     # AIInsightEngine, NLQueryEngine (Claude-powered)
│   ├── forecasting.py   # TimeSeriesForecaster
│   ├── models.py        # AnalyticsResult (with ai_report JSONField)
│   ├── views.py         # Run, Results, Explorer, Ask, Forecast, AIReport
│   └── urls.py
├── datasets/            # Upload, list, detail, download
├── insights/            # Insight storage and display
├── dashboard/           # Overview, API docs, context processors
├── users/               # Custom User model, auth, profile
├── config/              # Settings, URLs, WSGI
├── templates/           # All HTML templates (dark theme)
├── static/              # CSS, JS, images
├── sample_data/         # Example e-commerce CSV
├── .env.example         # Environment template
├── requirements.txt     # Python dependencies
└── manage.py
```

---

## Production Deployment

### PostgreSQL
In `.env`:
```
DATABASE_URL=postgresql://user:pass@localhost:5432/datapulse_db
```

### Docker
```bash
docker-compose up --build
```

### Environment Variables (production)
```
SECRET_KEY=<50-char random string>
DEBUG=False
ALLOWED_HOSTS=yourdomain.com
DATABASE_URL=postgresql://...
OPENAI_API_KEY=sk-ant-...
```

---

## Supported File Formats

| Format | Extension | Notes |
|--------|-----------|-------|
| CSV | `.csv` | Auto-detect separator, encoding |
| Excel 2007+ | `.xlsx` | openpyxl engine |
| Excel Legacy | `.xls` | xlrd engine |

**Max upload size:** 50MB (configurable via `MAX_UPLOAD_SIZE_MB` in `.env`)

---

## API

REST API available at `/api/v1/`. Authentication: JWT tokens.

```bash
# Get JWT token
curl -X POST /api/v1/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"yourpass"}'

# List datasets
curl /api/v1/datasets/ \
  -H "Authorization: Bearer <token>"
```

---

## Troubleshooting

**"No module named django"** → Run `pip install -r requirements.txt`

**"Table doesn't exist"** → Run `python manage.py migrate`

**"OPENAI_API_KEY not set"** → AI features use rule-based fallback, everything still works

**Charts not loading** → Check browser console; ensure Chart.js CDN is reachable

**Upload fails** → Check `ALLOWED_UPLOAD_EXTENSIONS` in settings and file size

---

## Architecture Notes

### JSON Safety
All analytics results pass through `safe_serialize()` before saving to Django's `JSONField`. This converts:
- `numpy.int64/float64` → Python `int/float`
- `pandas.Timestamp` → ISO string
- `NaN/Infinity` → `null`
- `numpy.ndarray` → list

### Fail-Safe Pipeline
Each chart generator is independently wrapped in `try/except`. A failed heatmap won't prevent the revenue trend chart from saving. The orchestrator returns partial results rather than crashing.

### AI Graceful Degradation
If `OPENAI_API_KEY` is missing or the API call fails, `AIInsightEngine` and `NLQueryEngine` automatically return rule-based results. The platform is fully functional without AI.
