# Local setup

Use Node.js 22, Python 3.12 and a private Convex development project. The container route includes the native tools for PDF scans, legacy Word conversion and browser ingestion. Allow disk space for the image, downloaded models and index. Commands below start in the repository root unless indicated.

## 1. Prepare Convex

```sh
cd frontend
npm ci
npx convex dev
```

Select your development project. Wait for function synchronization and leave the process running while developing. Obtain the matching deployment URL and admin credential for the backend.

## 2. Configure the backend

Copy [backend/.env.example](../backend/.env.example) to `backend/.env`. Replace the example credentials. The following values are for a local container serving both the API and the UI.

| Variable | Local value or action |
| --- | --- |
| `CONVEX_URL`, `CONVEX_ADMIN_KEY` | Use the URL and matching admin credential for the private development deployment. |
| `SECRET_KEY`, `BACKEND_API_KEY` | Generate separate random secrets. Reserve the backend key for maintenance. |
| `ACCESS_TOKENS` | Map each personal token's lowercase SHA-256 hex digest to a unique identity and role. |
| `FRONTEND_URL` | Set to `http://localhost:8000` for the bundled UI. |
| `LANCEDB_PATH`, `LANCEDB_CONFIG_DIR` | Use `/app/data/lancedb` and `/app/data/lancedb_config` in the container. |
| `DEFAULT_LLM_PROVIDER` | Leave as `local` to use the evidence reader. |

Generate a personal token on a private terminal and store it in your secret manager. The first printed line is the sign-in token. The second is its digest.

```sh
python -c "import secrets, hashlib; token = secrets.token_urlsafe(32); print(token); print(hashlib.sha256(token.encode()).hexdigest())"
```

In `backend/.env`, replace the placeholder in `ACCESS_TOKENS={"<digest>":["operator-01","administrator"]}`. For a reader, generate a separate token and use the role `reader`. Supply the original token privately. Remove its digest and restart the backend to revoke access.

## 3. Start and verify

From the repository root, run:

```sh
docker compose up --build
```

Open [the bundled UI](http://localhost:8000), sign in and follow the [sample upload and citation check](USER_GUIDE.md). The first request that needs a model may take longer while it downloads. Compose mounts the host's `./data` directory at `/app/data`. Run `docker compose down` to stop the service.

## Native development on Windows

Install LibreOffice Writer and English Tesseract data. Make the LibreOffice executable discoverable and point `TESSDATA_PREFIX` to the directory containing `eng.traineddata`. In `backend/.env`, change the index and config paths to writable local directories, set `HF_HOME` in your shell to a persistent cache directory and use `FRONTEND_URL=http://localhost:3000`.

From a new PowerShell terminal, run:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install torch==2.15.0 torchvision==0.29.1 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

In another terminal, run `npm run dev` from `frontend`. Open [the development UI](http://localhost:3000). Vite proxies the default `/api` requests to port 8000. For browser-assisted web ingestion, install the matching Chromium binary with `python -m playwright install chromium --only-shell` in the same environment before enabling the feature.
