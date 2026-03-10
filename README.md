# DataPulse — SaaS Analytics Dashboard

> A production-ready SaaS analytics platform built with Django, Pandas, and Plotly. Upload CSV or Excel datasets and instantly receive interactive charts, automated business insights, and data quality reports.

---

## 📸 Features at a Glance

| Feature | Description |
|---|---|
| 🔐 **User Auth** | Registration, login, profile, session management |
| 📤 **Dataset Upload** | CSV & Excel support, drag-and-drop, 50MB limit |
| ⚙️ **Analytics Engine** | Pandas-powered: cleaning, profiling, quality scoring |
| 💡 **Auto Insights** | Revenue trends, growth rates, anomaly detection, segmentation |
| 📊 **Interactive Charts** | Revenue trend, category split, top products, heatmap, correlation matrix |
| 🎯 **Data Quality** | Missing value detection, duplicate analysis, quality score |
| 🔌 **REST API** | Full API with token authentication and DRF browsable interface |
| 🐳 **Docker Ready** | Dockerfile + docker-compose with PostgreSQL + Nginx |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Browser / API Client                  │
└──────────────────────────┬──────────────────────────────┘
                           │
                    ┌──────▼──────┐
                    │    Nginx    │  ← Reverse proxy, static files
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │   Django    │  ← Views, DRF API, Auth
                    │  (Gunicorn) │
                    └──────┬──────┘
                           │
           ┌───────────────┼───────────────┐
           │               │               │
    ┌──────▼─────┐  ┌──────▼──────┐  ┌────▼──────┐
    │  Analytics │  │  PostgreSQL  │  │   Media   │
    │   Engine   │  │  (datasets, │  │  (files)  │
    │  (Pandas)  │  │  analytics, │  │           │
    └────────────┘  │  insights)  │  └───────────┘
                    └─────────────┘
```

### Module Structure

```
SaaS_Analytics_Dashboard/
│
├── manage.py                    ← Django entry point
├── requirements.txt             ← Python dependencies
├── Dockerfile                   ← Container build
├── docker-compose.yml           ← Full stack orchestration
├── nginx.conf                   ← Nginx reverse proxy config
├── .env.example                 ← Environment variable template
├── README.md
│
├── config/                      ← Django project config
│   ├── settings.py              ← All settings (env-driven)
│   ├── urls.py                  ← Root URL routing
│   ├── api_urls.py              ← Versioned REST API routing
│   └── wsgi.py
│
├── users/                       ← Auth & profile module
│   ├── models.py                ← Custom User + UserActivity
│   ├── views.py                 ← Register, Login, Profile CBVs
│   ├── forms.py                 ← Registration, login, profile forms
│   ├── serializers.py           ← DRF serializers
│   ├── api_views.py             ← REST API views
│   └── signals.py               ← Post-save hooks
│
├── datasets/                    ← Upload & management module
│   ├── models.py                ← Dataset, DatasetColumnMapping
│   ├── views.py                 ← Upload, list, detail, delete CBVs
│   ├── forms.py                 ← Upload form with validation
│   └── management/commands/seed_demo.py  ← Demo data loader
│
├── analytics/                   ← Core analytics module
│   ├── engine.py                ← DataProcessor, DataProfiler,
│   │                               InsightGenerator, ChartDataBuilder,
│   │                               AnalyticsOrchestrator
│   ├── models.py                ← AnalyticsResult
│   └── views.py                 ← Run analytics, display results
│
├── insights/                    ← Generated insights module
│   └── models.py                ← Insight (typed, with trend metadata)
│
├── dashboard/                   ← Main dashboard module
│   ├── views.py                 ← Overview, API docs
│   └── context_processors.py   ← Global template context
│
├── templates/                   ← HTML templates
│   ├── base.html                ← Dark sidebar layout
│   ├── dashboard/overview.html  ← KPI cards + activity feed
│   ├── analytics/results.html   ← Full analytics dashboard
│   ├── datasets/                ← Upload, list, detail
│   └── users/                   ← Login, register, profile
│
├── static/                      ← CSS / JS / images
├── media/                       ← Uploaded files
├── logs/                        ← Application logs
└── sample_data/                 ← Example datasets
    └── ecommerce_sales_2023.csv ← 1,818-row e-commerce dataset
```

---

## 🚀 Quick Start (Local)

### Prerequisites
- Python 3.10+
- PostgreSQL 13+
- Git

### Step 1 — Clone & setup

```bash
git clone https://github.com/yourname/saas-analytics-dashboard.git
cd saas-analytics-dashboard

# Create virtual environment
python -m venv venv
source venv/bin/activate       # Linux/Mac
# venv\Scripts\activate        # Windows

# Install dependencies
pip install -r requirements.txt
```

### Step 2 — Configure environment

```bash
cp .env.example .env
```

Edit `.env`:
```env
SECRET_KEY=your-50-char-random-secret-key
DEBUG=True
DATABASE_URL=postgresql://your_user:your_pass@localhost:5432/analytics_db
```

### Step 3 — Create the database

```bash
# In PostgreSQL shell:
psql -U postgres
CREATE DATABASE analytics_db;
CREATE USER analytics_user WITH PASSWORD 'analytics_pass';
GRANT ALL PRIVILEGES ON DATABASE analytics_db TO analytics_user;
\q
```

### Step 4 — Run migrations & seed demo data

```bash
python manage.py migrate
python manage.py seed_demo
```

This creates:
- **Demo user:** `demo@datapulse.io` / `Demo@12345`
- **Admin user:** `admin@datapulse.io` / `Admin@12345`
- A pre-analyzed sample dataset with insights and charts

### Step 5 — Start the server

```bash
python manage.py runserver
```

Open → **http://localhost:8000**

Log in with `demo@datapulse.io` / `Demo@12345` to see the full dashboard.

---

## 🐳 Docker (Recommended)

### One-command startup

```bash
# 1. Copy env file
cp .env.example .env

# 2. Build and start all services
docker-compose up --build

# 3. Seed demo data (in a new terminal)
docker-compose exec web python manage.py seed_demo

# 4. Open in browser
# http://localhost  (via Nginx)
# OR
# http://localhost:8000  (direct Django)
```

### Useful Docker commands

```bash
# Run in background
docker-compose up -d

# View logs
docker-compose logs -f web

# Stop everything
docker-compose down

# Stop and remove volumes (resets database)
docker-compose down -v

# Open Django shell inside container
docker-compose exec web python manage.py shell

# Run migrations
docker-compose exec web python manage.py migrate

# Create superuser manually
docker-compose exec web python manage.py createsuperuser
```

---

## 📊 Using the Dashboard

### 1. Upload a Dataset
- Click **Upload Dataset** in the sidebar
- Drag & drop `sample_data/ecommerce_sales_2023.csv`
- Give it a name and click **Upload & Process**

### 2. Run Analytics
- From the dataset detail page, click **Run Analytics**
- The engine will auto-detect column roles (date, revenue, category, etc.)
- Processing takes 2–10 seconds depending on dataset size

### 3. View Results
The analytics dashboard shows:
- **KPI Cards** — row count, column count, data quality score
- **Insights Panel** — 6–10 auto-generated business insights
- **Revenue Trend** — monthly bar chart + moving average line
- **Category Split** — doughnut chart by revenue share
- **Top Products** — horizontal bar chart, top 10
- **Customer Segments** — RFM-based pie chart
- **Sales Heatmap** — revenue by day-of-week × month (Plotly)
- **Column Profiles** — per-column stats table
- **Correlation Matrix** — numeric column correlations (Plotly)

### 4. REST API
```bash
# Get your token
curl -X POST http://localhost:8000/api/v1/auth/token/ \
  -d "username=demo@datapulse.io&password=Demo@12345"

# List datasets
curl -H "Authorization: Token YOUR_TOKEN" \
  http://localhost:8000/api/v1/datasets/

# Get insights for a dataset
curl -H "Authorization: Token YOUR_TOKEN" \
  http://localhost:8000/api/v1/insights/YOUR_DATASET_ID/
```

Browsable API: **http://localhost:8000/api/v1/**

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3.11, Django 4.2 |
| **API** | Django REST Framework 3.14 |
| **Data Processing** | Pandas 2.1, NumPy 1.26 |
| **Charts** | Chart.js 4.4 (frontend), Plotly 5.18 (heatmaps) |
| **Database** | PostgreSQL 15 |
| **Auth** | Django Auth + DRF Token Auth |
| **Frontend** | Bootstrap 5, Phosphor Icons |
| **Deployment** | Docker, Nginx, Gunicorn |
| **Static Files** | WhiteNoise |

---

## 🔧 Admin Panel

Access at **http://localhost:8000/admin/**  
Login: `admin@datapulse.io` / `Admin@12345`

Admin capabilities:
- Manage users and plans
- View all uploaded datasets
- Monitor analytics results
- Review generated insights
- View user activity logs

---

## 📁 Sample Dataset

`sample_data/ecommerce_sales_2023.csv` — 1,818 e-commerce orders with:
- 7 product categories
- 5 global regions
- 200 unique customers
- Intentional ~3% missing values and ~1% duplicates (for quality demo)

See `sample_data/README.md` for full column documentation.

---

## ⚙️ Environment Variables Reference

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | (required) | Django secret key |
| `DEBUG` | `False` | Debug mode |
| `ALLOWED_HOSTS` | `localhost` | Comma-separated allowed hosts |
| `DATABASE_URL` | (required) | PostgreSQL connection URL |
| `POSTGRES_DB` | `analytics_db` | Database name (Docker) |
| `POSTGRES_USER` | `analytics_user` | Database user (Docker) |
| `POSTGRES_PASSWORD` | `analytics_pass` | Database password (Docker) |
| `MAX_UPLOAD_SIZE_MB` | `50` | Max file upload size |

---

## 🤝 Contributing

1. Fork the repo
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Commit: `git commit -m 'Add my feature'`
4. Push: `git push origin feature/my-feature`
5. Open a Pull Request

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

Built with ❤️ using Django, Pandas, and Chart.js
