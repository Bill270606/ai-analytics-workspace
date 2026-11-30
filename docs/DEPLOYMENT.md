# Deployment

Two ways to put the app online. Both are free to start.

| | Streamlit Community Cloud | Docker (your computer or any server) |
|---|---|---|
| Cost | Free | Free on your own machine; a server costs money |
| Setup | A few clicks, no install | Install Docker |
| Your data | **Wiped when the app restarts or redeploys** | Kept in a Docker volume |
| Good for | A public demo with sample data | Real use |

## Option 1: Streamlit Community Cloud (free demo)

1. Sign in at <https://share.streamlit.io> with your GitHub account.
   Private repositories work: Streamlit asks for extra GitHub permission and adds a read-only deploy key.
2. Click **Create app**, choose to deploy from a GitHub repository, then fill in:
   - Repository: `Bill270606/ai-analytics-workspace`
   - Branch: `main`
   - Main file path: `app.py`
3. Open **Advanced settings**:
   - Python version: **3.13**
   - Secrets (TOML format):
     ```toml
     SEED_DEMO_DATA = "true"
     DEMO_PASSWORD = "choose-a-demo-password"
     # ANTHROPIC_API_KEY = "sk-ant-..."   # optional; without it the AI page uses Demo mode
     ```
     Streamlit passes these values to the app as environment variables, so the code needs no change.
4. Click **Deploy**. The first start takes a few minutes while the libraries install.

**Limits to know:**
- The disk is temporary. Uploaded files, accounts and reports disappear when the app restarts
  (after a redeploy, a reboot, or sleeping). `SEED_DEMO_DATA` recreates the demo company each time,
  so the demo always works. Do not use this option for real company data.
- Everyone who opens the demo can sign in to the same demo company. Anyone can also create
  their own company, which is kept until the next restart.
- The app may go to sleep when nobody uses it. The first visitor wakes it up, which takes a moment.
- Never write the API key in the code or commit `.env`. Put it only in the Secrets box.

## Option 2: Docker (keeps your data)

Install Docker Desktop, then in the project folder:

```bash
cp .env.example .env          # optional: add ANTHROPIC_API_KEY
docker compose up -d --build  # build the image and start in the background
# open http://localhost:8501
docker compose logs -f        # watch the logs
docker compose down           # stop (data is kept)
```

The database and uploaded files live in the Docker volume `analytics-data`, mounted at
`/app/storage`. They survive restarts and rebuilds. `docker compose down -v` deletes them.

**Backup:**

```bash
docker run --rm -v ai-analytics-workspace_analytics-data:/data -v "$PWD":/backup alpine \
    tar czf /backup/storage-backup.tgz -C /data .
```

To put it on the internet, run the same commands on a server (VPS) and put a web server with HTTPS
(for example Caddy or Nginx) in front of port 8501. Streamlit itself does not provide HTTPS.

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | empty | Claude API key. Empty = Demo mode |
| `CHAT_MODEL` | `claude-opus-5-5` | Claude model for the analyst |
| `CHAT_EFFORT` | `medium` | How much the model thinks: `low` … `max` (higher = slower, costs more) |
| `DATABASE_PATH` | `storage/app.db` | SQLite file location |
| `SEED_DEMO_DATA` | `false` | `true` = create a demo company with sample data when the database is empty |
| `DEMO_PASSWORD` | `demo-password` | Password of the demo account `demo@example.com` |

## Security checklist

- [x] API key only in environment variables or hosting secrets; `.env` is git-ignored and docker-ignored
- [x] The key is read only in `agent/client.py` and never sent to the browser
- [x] Passwords hashed with bcrypt; 5 wrong passwords lock that email for 5 minutes
- [x] Users see Python error types only, never tracebacks (`.streamlit/config.toml`)
- [x] Upload limit 50 MB, only `.csv` and `.xlsx`, files checked before they are stored
- [x] Container runs as a normal user; only `/app/storage` is writable
- [x] Every query and file path is scoped by company
- [ ] Before real use: use HTTPS, choose a strong `DEMO_PASSWORD` or turn the demo off, and back up the volume
