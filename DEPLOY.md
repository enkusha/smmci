# Deployment Guide — Frontend + Backend

Overview

- Frontend: Next.js app in `frontend/` — can be deployed to Vercel (native Next.js) or Render.
- Backend: FastAPI app in `app/` — deploy using the included `Dockerfile` to Render or any Docker-capable host.

Pre-reqs

- GitHub repo connected to your chosen host (Render or Vercel).
- Install CLIs locally if you plan to use them: `render` (optional) or `vercel` (optional).

Backend

Use the included `Dockerfile` and deploy to Render (recommended) or any Docker-capable host. The repo also contains `render.yaml` which defines the `backend` and `frontend` services for Render.

Set the same secrets/envs your app requires (e.g., `DATABASE_URL`, `SESSION_SECRET`, `FRONTEND_URL` / `NEXT_PUBLIC_API_URL`) in the host dashboard.

Notes about heavy ML dependencies

- `requirements.txt` includes `torch`, `transformers`, `easyocr`, and other CV/ML libs. This will make the Docker image large and builds slow on free tiers.
- If builds time out or you hit resource limits, consider:
  - Removing heavy deps from the server image and running ML workload on a separate service with GPU (paid) or a specialized inference API.
  - Building the image locally and pushing to a container registry, then pointing Render/host to that image.

Frontend — Vercel (recommended)

1. Sign up and connect your GitHub repo at https://vercel.com

2. Create a new project and pick the `frontend/` directory as the root for the project.
   - Framework: Next.js
   - Build command: `npm run build`
   - Output directory: leave default (Next-managed)

3. Set environment variables in Vercel Project Settings (e.g., `NEXT_PUBLIC_API_URL=https://<your-backend-url>`)

4. Deploy — Vercel will build and publish; a URL is provided when complete.

Render (single-provider) — quick start

1. Sign up at https://render.com and connect your GitHub repo.

2. Option A — with `render.yaml` (recommended):

- Place `render.yaml` in the repo root (included in this project). Render will detect it and create both services automatically.

3. Option B — manual:

- Create a new **Web Service** for the backend using Docker and point to the repo root (Render will use the `Dockerfile`).
- Create a new **Web Service** for the frontend pointing to the `frontend/` directory, set Build Command to `npm install && npm run build` and Start Command to `npm run start`.

4. Set environment variables in Render Dashboard (DATABASE_URL, SESSION_SECRET, NEXT_PUBLIC_API_URL, etc.)

5. Deploy — Render will build and publish; visit `https://<your-backend>.onrender.com/health` to verify.

Notes: This repo includes `render.yaml` which defines both `backend` (Docker) and `frontend` (Node) services. The backend will use the `Dockerfile` present at the repo root.

Troubleshooting tips

- If pip install of `torch` fails in Docker, try installing a CPU wheel explicitly or use a base image with torch preinstalled.
- If the app needs more memory during build, consider building the image locally and pushing to a registry so the host can pull the pre-built image.

What's next

- After you deploy, set `NEXT_PUBLIC_API_URL` in the frontend and redeploy the frontend from Vercel/Render. If you'd like, I can walk you through the Render dashboard steps or produce exact CLI commands and env values to set.
