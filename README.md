# AI Analytics Workspace

An AI-powered business data analytics workspace: upload company datasets, check data quality,
explore KPIs and charts, and ask an AI Data Analyst (Claude + tool calling) questions in plain language.

Built step by step in 10 phases, all done. Phase 10 added deployment: Docker, Streamlit Community Cloud, login protection and demo data. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/TESTING.md](docs/TESTING.md). Without `ANTHROPIC_API_KEY` the AI page runs in a free **Demo mode** that uses the same analysis tools.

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

# 3. Create your local settings file (the API key is optional: without it the AI page runs in Demo mode)
cp .env.example .env               # Windows: copy .env.example .env

# 4. Check everything and create the database
python scripts/check_env.py

# 5. Run tests and the app
pytest
streamlit run app.py

# Optional: a demo company with the sample data (sign in as demo@example.com / demo-password)
python scripts/seed_demo.py
```

### Run with Docker instead

```bash
docker compose up -d --build   # then open http://localhost:8501
```

Data is kept in a Docker volume. For free online hosting (Streamlit Community Cloud) and
the security checklist, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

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

## Try it with sample data

```bash
python sample_data/generate_samples.py   # regenerates the two sample files
```

Create a company workspace on the sign-in page, then upload `sample_data/company_a_sales.csv`
(English columns, deliberate data problems) or `sample_data/company_b_sales.xlsx` (Vietnamese columns, clean).
