# Deployment and operations

## Railway and Vercel

1. Synchronize the Convex functions to the intended deployment. Set its URL and server credential, personal token digests and backend secrets in the backend service variables. Use the [configuration guide](SETUP.md) for their formats.
2. Choose the repository root as the Railway service root. [railway.json](../railway.json) builds the [Dockerfile](../Dockerfile), checks `/ping` and selects one replica. Mount a writable persistent volume at `/app/data`. Keep `LANCEDB_PATH`, `LANCEDB_CONFIG_DIR` and `HF_HOME` under that mount. Budget for temporary files as well as models and index generations.
3. For the bundled UI, set `FRONTEND_URL` to the service origin. For a separate Vercel UI, use its origin instead and set `VITE_API_URL` to the public backend URL ending in `/api/v1` **before building the frontend**. Keep privileged credentials in the backend service.
4. After an authorized deployment, check `/ping`, sign in and inspect **Settings → Health**. Upload a synthetic source and verify an answer and citation. Restart with the same volume and verify the answer and chat history again.

Staging exceeded 2 GB of working memory. The default concurrency limits are four queries and two uploads per process. Admission timeouts return HTTP 503 with `Retry-After`. Test a sustained mix of readers and uploads on the selected machine before setting a capacity target. [Release status](engagement/STATUS.md)

## Optional extraction and generation

| Integration | Configuration and verification |
| --- | --- |
| Private PaddleOCR layout parsing | In a separate environment install `paddlepaddle==3.3.1`, `paddleocr[doc-parser]==3.8.0` and `paddlex[serving]==3.8.0`. Run `paddlex --serve --pipeline PP-StructureV3 --device cpu --host 127.0.0.1 --port 8080`. Set `PADDLE_LAYOUT_URL` to the reachable private endpoint ending in `/layout-parsing`. Loopback works when both processes share a network namespace. |
| Modal layout worker | With an authorized Modal workspace, run `modal deploy deployment/modal_ocr.py` from the root. Configure the endpoint above and the backend's `MODAL_OCR_KEY` and `MODAL_OCR_SECRET`. Check cold start, memory and a synthetic page. Compute and storage may incur charges. |
| Sarvam Indic OCR | Set `SARVAM_API_KEY` and a positive `SARVAM_MAX_PAGES_PER_DOCUMENT`. Opt in per PDF. The cap applies to each ingestion attempt. A provider failure or exhausted budget fails the job. Previously submitted pages may incur charges on retry. |
| Hosted answers | Configure the provider credential and supported model ID. Retrieved passages go to the selected provider. `REMOTE_FALLBACK_PROVIDERS` defaults to an empty list. Only add providers approved to receive that evidence. |

## Recovery and release checks

The [staging browser journey](../backend/tests/staging_journey.py) exercises the user workflow. The [staging restore check](../backend/tests/staging_restore.py) uploads a synthetic original, verifies its hash and rebuilds the index twice. Use the scripts' staging configuration and a dedicated development deployment.

Before onboarding users, restore the authoritative Convex data into a fresh private deployment and rebuild onto an empty index volume. Compare original hashes, counts, chat owners and cited answers. Record elapsed recovery time and the latest recovered write. Record target-hardware load results and qualify each enabled external provider. See the [production plan](engagement/PRODUCTION_PLAN.md) for acceptance criteria.
