# POWERGRID SmartOps

**Deployment status.** The hosted frontend is online. Railway is on hold, so hosted document uploads and chat are unavailable. A free local demo is supported. Hosting the existing backend exceeds Railway Free memory. See the [release status and free hosting options](docs/engagement/STATUS.md).


SmartOps indexes a shared document library and answers questions with source references. Administrators add PDFs, Word files, UTF-8 text and public web pages. Readers search the shared library and have individual chat histories. This access model assumes everyone admitted to the library may read every document.

## Run locally

1. Install Python 3.12 and Node 22. From `frontend`, run `npm ci` and `npx convex dev` against a private development project to generate bindings and synchronize the database functions.
2. From `backend`, create and activate a Python virtual environment, install `requirements.txt`, and copy `.env.example` to `.env`. Set the matching Convex URL and server admin credential. Use a writable persistent directory for `LANCEDB_PATH`. Keep the model cache on disk across restarts.
3. For each user generate a random personal token using a secret manager. Set `ACCESS_TOKENS` to a JSON object mapping the lowercase SHA-256 hex digest of the token to a two-item array such as `["operator-01","administrator"]` or `["reader-01","reader"]`. Give each user their own original token privately. Removing the digest revokes access after configuration reload. Generate a separate random backend maintenance key. Keep all credentials on the server.
4. Set `FRONTEND_URL` to the browser origin. Start `uvicorn app.main:app --port 8000` from `backend`. Start `npm run dev` from `frontend` with `VITE_API_URL=http://localhost:8000/api/v1`. Sign in with a personal token, upload a document, wait for indexing, and ask a question using a fact from that document.
5. The local reader extracts short answers from evidence. Configure an API credential and a supported model ID for generative answers. Hosted generation sends retrieved passages to the selected provider. Use local mode when material must stay on the backend.

## PDFs and OCR

The PDF pipeline processes pages in order, stages embeddings on disk, and publishes the completed document index. Text chunks retain one-based PDF page numbers. The default upload limit is 150 MB. Wall time depends on page count, resolution, text density and the OCR route. Native extraction handles text columns and ruled tables. English scans use Tesseract. Install its English trained data and set `TESSDATA_PREFIX` to the directory containing `eng.traineddata`. Optional Florence captioning processes embedded images. Install LibreOffice Writer for legacy binary Word files.

To add private layout OCR, use a separate Python environment on a machine sized for the models. Install `paddlepaddle==3.3.1`, `paddleocr[doc-parser]==3.8.0` and `paddlex[serving]==3.8.0`. Start `paddlex --serve --pipeline PP-StructureV3 --device cpu --host 127.0.0.1 --port 8080`. Set `PADDLE_LAYOUT_URL=http://127.0.0.1:8080/layout-parsing` when both processes share a host. For separate machines use an access-controlled private endpoint. The worker downloads several models on first start. Each selected page requires CPU or GPU time. [PP-StructureV3 documentation](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PP-StructureV3.html)

For Indic scans, set `SARVAM_API_KEY` and a positive `SARVAM_MAX_PAGES_PER_DOCUMENT`, then select the Sarvam option when uploading that PDF. The backend sends individual selected page images to Sarvam. The cap applies per ingestion attempt. A provider error or exhausted page budget fails the job and preserves the previous index. Earlier submitted pages may incur provider charges. [Sarvam Document AI](https://docs.sarvam.ai/api-reference/doc-ai/job/parse)

## Hosting and checks

Serve the frontend on Vercel or use the root container for a single-host deployment. Set the frontend API URL before building. Keep Convex functions and credentials server-side. Use one backend worker with persistent LanceDB storage, a persistent model cache and writable temporary disk. Configure a backup for sources and index, and rehearse restore before onboarding users.

Railway Free offers 0.5 GB RAM and a 0.5 GB volume. A staging run using the existing BGE model exceeded 2 GB of working memory. Place the Python service and layout worker on adequately sized hardware before routing user traffic. The deployment owner controls the Railway trigger. [Railway plans](https://docs.railway.com/pricing/plans)

Run `python -m unittest discover -s tests` in the backend virtual environment and `npm run lint` and `npm run build` in the frontend. The private browser journey in `backend/tests/staging_journey.py` uses real models and writes disposable synthetic records. Its configuration requires a dedicated staging Convex deployment. The release record is in [engagement status](docs/engagement/STATUS.md).

## Deferred Railway and Modal deployment

Choose the repository root as the Railway service root. The root railway.json selects the Dockerfile. Mount writable storage at /app/data and set HF_HOME=/app/data/huggingface and LANCEDB_PATH=/app/data/lancedb. Set FRONTEND_URL to the service origin for the bundled UI. Configure the backend credentials in Railway variables and use one replica. Check authenticated health, upload, citation and persistence across a restart before opening access.

For optional private layout OCR, authenticate the Modal CLI to your workspace and run modal deploy deployment/modal_ocr.py. Set PADDLE_LAYOUT_URL to the resulting HTTPS modal.run endpoint with /layout-parsing appended. Store the Modal proxy token pair in MODAL_OCR_KEY and MODAL_OCR_SECRET on the backend. Warm the worker with a synthetic page before enabling it. The first start downloads models. The CPU and memory values are initial sizing choices. Modal bills for compute and storage. The backend still runs embedding and retrieval models.

## Recovery and load limits

The backend stamps each published chunk with its ingestion job ID. It finalizes document and job status together in Convex. On startup it checks the index before reprocessing unfinished jobs. While running, it reconciles published jobs and durable deletion requests every 30 seconds. Deleting a document with active ingestion returns HTTP 409. Keep one backend replica on the persistent index volume.

MAX_CONCURRENT_QUERIES defaults to four and MAX_CONCURRENT_UPLOADS defaults to two per process. When admission times out, the API returns HTTP 503 with Retry-After. Size these settings against the deployed machine and its latency target. Multipart request parsing occurs before admission, so the hosting layer also needs adequate temporary disk and request limits.

Remote generation uses the selected provider. An administrator can configure REMOTE_FALLBACK_PROVIDERS as a JSON array of additional providers permitted to receive evidence. Its default is empty. Invalid or missing generated evidence references trigger the local reader. A valid reference identifies an actual retrieved passage; answer quality still needs evaluation against labelled questions.

The standalone private restore check is backend/tests/staging_restore.py. It requires an explicitly designated staging Convex URL, backend credentials and the embedding model. It creates a uniquely named synthetic record, verifies the source hash and two reindexes, and removes the fixture. For the release image, run docker run --rm --network none -e PYTHONPATH=. IMAGE python tests/container_runtime.py using the built image name in place of IMAGE.
