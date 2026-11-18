# Multimodal Social Media Monitoring and Comment Analysis

FastAPI + Next.js app for connecting YouTube accounts/sources, ingesting videos and comments, and running sentiment / text / vision analysis.

## What you need

- Python 3.12
- Node.js 20+
- PostgreSQL 14+
- A YouTube Data API key
- Google OAuth credentials if you want account connection/login flows

## 1. Set up the backend

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Install Python dependencies:

```bash
pip install -r requirements.txt
```

The ML dependencies are large (`torch`, `transformers`, `easyocr`, `opencv-python`, etc.), so the first install can take several minutes.

## 2. Configure environment variables

Copy the sample env file:

```bash
cp .env.example .env
```

Edit `.env` and fill in at least:

```env
DATABASE_URL=postgresql://postgres:password@localhost:5432/brandintel
DATABASE_CONNECT_TIMEOUT_SECONDS=10
YOUTUBE_API_KEY=your_youtube_api_key_here
SESSION_SECRET_KEY=change_this_to_a_random_secret_key_minimum_32_chars
FRONTEND_URL=http://localhost:3000
```

For Google OAuth flows, also set:

```env
GOOGLE_CLIENT_ID=your_google_client_id_here
GOOGLE_CLIENT_SECRET=your_google_client_secret_here
GOOGLE_REDIRECT_URI=http://localhost:5000/auth/youtube/callback
```

Optional backend values:

```env
PORT=5000
ENV=development
APP_URL=http://localhost:5000
SCHEDULER_ENABLED=false
SCHEDULER_STARTUP_DELAY_SECONDS=60
SCHEDULER_RUN_ANALYSIS=false
INGESTION_RUN_TEXT_PROCESSING=false
```

## 3. Create the database

Create a local PostgreSQL database that matches your `DATABASE_URL`:

```bash
createdb brandintel
```

If your PostgreSQL user/password/database differ, update `DATABASE_URL` in `.env`.

Run migrations:

```bash
python -m app.db.migrate
```

## 4. Run the backend

Start FastAPI:

```bash
uvicorn app.main:app --reload --port 5000
```

Check that it is alive:

```bash
curl http://localhost:5000/health
```

For a fuller local diagnostic, including scheduler state, source counts,
ingestion totals, and pending analysis count:

```bash
curl http://localhost:5000/status
```

API docs are available at:

```text
http://localhost:5000/docs
```

## 5. Run the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://localhost:3000
```

The frontend proxies `/api/*` requests to the backend through `frontend/next.config.ts`. By default the frontend API client uses that proxy, which points to `http://localhost:5000`.

To call a different backend URL directly, create `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:5000
```

Then restart `npm run dev`.

## 6. Run analysis in a separate worker

Keep the FastAPI server responsive by leaving heavy analysis out of the web
process:

```env
SCHEDULER_RUN_ANALYSIS=false
INGESTION_RUN_TEXT_PROCESSING=false
```

Then run the NLP analysis worker service in a separate terminal:

```bash
source venv/bin/activate
python -m app.workers.analysis_worker
```

This long-running worker polls `analysis_worker_runs` for queued jobs. When
you click **Run analysis now** in the dashboard, the app creates a queued run;
the worker atomically claims it, processes pending comments for that workspace,
updates comment sentiment/aspect scores/topics, refreshes rollups, and creates
threshold alerts.

For a one-off backfill of a single workspace without keeping the worker alive:

```bash
source venv/bin/activate
python -m app.workers.analysis_worker --once --workspace-name AK47
```

The dashboard also starts a short-lived worker process when you queue a manual
run, so the feature works locally even if the service worker is not already
running. Queued runs are claimed only while they are still `queued`, which keeps
multiple workers from processing the same run.

The first worker run may download or load transformer models and can take a
while. That work happens outside the FastAPI request path, so the UI should stay
responsive.

## Useful verification commands

Run the backend endpoint contract tests:

```bash
source venv/bin/activate
python -m unittest tests.test_api_contracts
```

Run the text processing pipeline smoke test:

```bash
source venv/bin/activate
python run_pipeline_test.py
```

Run the end-to-end pipeline test:

```bash
source venv/bin/activate
python run_e2e_pipeline_test.py
```

Run the vision pipeline smoke test:

```bash
source venv/bin/activate
python demo_vision_pipeline.py
```

These scripts may download ML models the first time they run.

## Troubleshooting

- `ModuleNotFoundError: No module named 'cv2'`: install backend dependencies with `pip install -r requirements.txt`.
- Backend health shows `db: disconnected`: confirm PostgreSQL is running, `DATABASE_URL` is correct, and migrations have been applied.
- Page stays on the loading spinner: stop and restart the backend, then confirm `curl http://localhost:5000/health` returns JSON. If `SCHEDULER_ENABLED=true`, keep `SCHEDULER_STARTUP_DELAY_SECONDS` above `0`. Leave `SCHEDULER_RUN_ANALYSIS=false` and `INGESTION_RUN_TEXT_PROCESSING=false` locally unless you are ready for heavy OCR/NLP model work.
- Frontend API calls fail: make sure the backend is running on port `5000`, then restart the frontend after changing `NEXT_PUBLIC_API_URL`.
- Install or startup is slow: the ML/CV dependencies and model downloads are heavy on first setup.

## Deployment

See `DEPLOY.md` for Render/Vercel deployment notes.
