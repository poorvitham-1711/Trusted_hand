# Trusted Hand

Trusted Hand is a borrower-facing lending app prototype with a standalone HTML frontend and a FastAPI backend.

## Project files

- `trusted-hand-user.html` — standalone frontend
- `trusted-hand-backend/th/app/` — FastAPI application
- `trusted-hand-backend/th/requirements.txt` — Python dependencies
- `trusted-hand-backend/th/.env.example` — local environment-variable template
- `trusted-hand-backend/th/tests/` — backend tests

The backend's full endpoint and feature documentation is in [trusted-hand-backend/th/README.md](trusted-hand-backend/th/README.md).

## Run locally

From the repository root:

```powershell
Set-Location trusted-hand-backend\th
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

Set a unique `SECRET_KEY` in `.env`. Serve `trusted-hand-user.html` from the repository root using a local web server, then open it in a browser. The frontend defaults to `http://localhost:8000/api/v1`; an alternate API URL can be supplied as the `api` query parameter.

Keep the backend running in the first terminal. In a second terminal, from the repository root, run:

```powershell
python -m http.server 5173 --bind 127.0.0.1
```

Open `http://127.0.0.1:5173/trusted-hand-user.html?api=http://127.0.0.1:8000/api/v1` (do not open the HTML as a `file://` URL). In demo mode, borrower sign-in is `Priya Sharma` / `Demo@123`; registration email codes are shown on screen.

Run tests from `trusted-hand-backend\th` with `python -m pytest`.

## Deployment

Deploy the backend and static frontend as separate services on your chosen hosting platform:

1. Use `trusted-hand-backend/th` as the backend working directory. Install `requirements.txt` and start the API with `uvicorn app.main:app --host 0.0.0.0 --port <platform-port>`.
2. Publish `trusted-hand-user.html` as a static site from the repository root. Open it with `?api=https://<backend-host>/api/v1` so it calls the deployed API.
3. Configure the backend's `CORS_ORIGINS` with the exact deployed frontend origin. Set a strong, unique `SECRET_KEY`, a persistent production database URL, and working SMTP settings.
4. Set `DEMO_MODE=false` and `SEED_DEMO_DATA=false` for production. Configure persistent storage for uploads or replace local uploads with a production storage service.

Do not upload `.env`, database files, virtual environments, caches, or user uploads. This prototype's Aadhaar/face checks and selected verification, lender, and admin features are simulated; review the backend README's “Before going live” section before handling real users or financial data. No hosting provider is assumed by this repository.
