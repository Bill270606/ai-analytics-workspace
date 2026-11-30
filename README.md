# AI Analytics Workspace

An AI-powered business data analytics workspace: upload company datasets, check data quality,
explore KPIs and charts, and ask an AI Data Analyst (Claude + tool calling) questions in plain language.

Built step by step in 10 phases. Current state: **Phase 3** (environment + database).

## Setup

Requires Python 3.11 or newer.

```bash
git clone https://github.com/Bill270606/ai-analytics-workspace
cd ai-analytics-workspace

# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. Install the exact library versions
pip install -r requirements.txt

# 3. Create your local settings file (the API key is only needed from Phase 7)
cp .env.example .env               # Windows: copy .env.example .env

# 4. Check everything and create the database
python scripts/check_env.py

# 5. Run tests and the app
pytest
streamlit run app.py
```

## Project layout

| Folder | Role |
| --- | --- |
| `ui/` | Streamlit pages and components (display only) |
| `core/services/` | Use cases called by the UI |
| `core/data/` | Loading, profiling, cleaning, column mapping |
| `core/analytics/` | KPI and analysis functions (single source of numbers) |
| `core/visualization/` | Plotly chart builders |
| `agent/` | Claude client, prompts, planner, tool-calling loop, tools |
| `db/` | SQLite schema, connection, queries (always filtered by `company_id`) |
| `config/` | Settings and environment variables |
| `storage/` | Runtime data, git-ignored |
