# Evidence and open findings

**Latest evidence.** The frontend is live, the private hosted Convex query passed, and Linux image build succeeded. Native runtime acceptance failed. Railway deployment is on hold. See the [current release decision and CI evidence](STATUS.md).


5 December 2026 · Local checkout at `52472da`. Source findings describe reachable code paths. Live exposure and customer impact were not tested.

| Priority | Finding and evidence | Required proof before closure |
|---|---|---|
| Critical before deployment | The browser reads a privileged API key in `frontend/src/lib/api.ts:7`. The admin check uses the same key in `backend/app/api/routes.py:132`. Ordinary API authentication permits requests when the key is absent in `backend/app/core/security.py:77`. Git history contains populated backend-key fields. | Private credential inventory, no privileged value in a built browser bundle, and ordinary users denied administrative actions. |
| Critical before deployment | Public Convex functions list documents, issue download links, modify jobs and delete chats without establishing identity or ownership. See `frontend/convex/documents.ts:68`, `chat.ts:97`, `jobs.ts:23` and `settings.ts:13`. The document schema has no owner or workspace field. | Test allowed and denied actions directly at each data boundary, including retrieval and downloads. |
| High | Reading the document list converts a database failure to an empty list. Reindex then deletes the active index before validating replacement sources. See `backend/app/services/convex_service.py:47` and `backend/app/api/routes.py:323`. | Synthetic storage outage, interrupted rebuild and missing original all preserve the last working search result. |
| High | The database wrapper returns an empty result on errors. Session creation substitutes a random ID, settings save reports success, and document deletion confirms success after independent stores are changed. See `backend/app/api/routes.py:219,240,277`. Optional create arguments can also be sent as null where Convex accepts omitted fields. | Contract tests against an isolated Convex deployment. Confirm failed writes, partial deletes and retries produce consistent UI and stored state. |
| High | URL validation covers the first address. Redirects, fetched images and browser navigation take separate network paths in `backend/app/services/web_ingestion.py:47,110,136`. | Apply destination controls at the network boundary and to every fetch. Test policy decisions with synthetic fixtures. |
| High | Jobs are persisted separately from in-process background work. A restart can strand accepted work. The browser retries 503s for writes as well as reads. See `backend/app/api/routes.py:140` and `frontend/src/lib/api.ts:59`. | Restart the worker during synthetic ingestion and retry a submitted request. One recoverable job and one indexed copy remain. |
| High | The frontend advisory check reported ten high-severity affected packages. The backend requirements use version ranges without a lock. Vision loads remote model code without an explicit revision in `backend/app/services/vision_service.py:43`. | Separate browser and build dependencies, review advisories, pin tested artifacts and repeat both ecosystem scans. |
| High for container delivery | Final container starts in `/app` while the Python application is copied under `/app/backend`. Compiled web assets are copied but FastAPI has no static mount. Docker and Compose health probes accept non-success HTTP responses. See `Dockerfile:43`, `docker-compose.yml` and `backend/app/main.py:195`. | Build the documented target, open the first page, refresh a nested route if served there, and prove a failing readiness check prevents promotion. |
| Medium | Settings are read and saved as preferences but provider/model, browser and vision execution paths consult process configuration. The settings screen can indicate success with no effect on subsequent work. | Change each advertised setting, reload, and verify its documented effect in the next operation. |
| Medium | Build-time TypeScript checks include only `src`. ESLint is missing. No tracked application test suite or CI workflow was identified. Dashboard defaults can display zero counts during a failed fetch. | Add separate Convex validation, reliable lint, failure-state UI tests and CI evidence. |

## Functional trace after owner feedback

The owner reports all features failed in use. No historical logs or failed input were supplied. The source trace identifies multiple independent breaks that could produce that experience.

| User action | Evidence from the current revision | Status |
|---|---|---|
| Upload a file and watch it finish | File uploads construct document and job arguments with optional fields explicitly set to Python None. The corresponding Convex validators permit absent values or the declared type. The backend suppresses database errors, so a file can be accepted without a job to poll. The screen starts polling in an unobserved promise. A polling error exits before it replaces the pending status. See `convex_service.py` methods create_document and create_job, `convex/documents.ts`, `convex/jobs.ts` and `KnowledgeBase.tsx:45`. | Contract mismatch established by source comparison. Actual upload and job completion unverified. |
| Reopen a conversation | Each user message supplies citations, provider and duration as None by default to a mutation expecting optional typed values. A write failure can be swallowed before an optimistic exchange is displayed. See `convex_service.py` append_message, `convex/chat.ts` appendMessage and `chatStore.ts` sendMessage. | Source-level failure path. No persistent conversation demonstrated. |
| Ask a question after restart | LanceDB initialization drops and recreates the active table if the stored vector dimension differs. A startup can succeed with an empty search index while Convex still lists documents. See `vector_store.py` initialize. | Conditional data-loss risk, not an observed historical event. Require a preservation test before using existing indexes. |

## Baseline

| Check run | Observed result |
|---|---|
| `git status --short --branch`, `git ls-files`, `git rev-list --all --count`, history path counts | Clean main at start. 67 tracked files and 22 reachable commits. Frequent changes include the HTTP client, routes, README and a historical frontend production configuration. |
| Redacted pattern scan of all reachable Git blobs | Scanned 213 text blobs and skipped one binary blob. A historical production env file matched a provider-key pattern and versions contained populated backend-key fields. Values were neither printed nor tested. Pattern coverage is limited. Provider-key classification and actual validity require private owner review. |
| `npm ci --ignore-scripts --no-audit --no-fund` in an isolated frontend copy | 178 packages installed after retrying with registry access. Dependency install scripts disabled for this baseline. |
| `npm run build` with Node 22.19.0 and npm 10.9.3 | TypeScript frontend check and Vite build passed. 1,594 modules. Main JS 319.58 kB, 102.83 kB gzip. CSS 21.57 kB, 4.87 kB gzip. Vite reported 3.69 seconds for bundling. No browser timing inferred. |
| `npm run lint` | Failed before analysis because ESLint was unavailable. |
| `npm audit` and lockfile audit | 17 affected package entries, including development dependencies. 0 critical, 10 high, 6 moderate and 1 low. High entries include direct dependencies Axios, PostCSS and Vite plus browserslist, follow-redirects, form-data, nanoid, react-router, source-map-js and ws. Counts do not measure runtime reachability. |
| Tool and test inventory | Git, GitHub CLI, Node, npm, Railway CLI and Vercel CLI available. Python launcher reported no installed runtimes. Docker absent from command lookup. GitHub, Vercel, design and other connector tools are advertised by the session. Account ownership, target projects, design entitlements and billing unverified. |
| Runtime support check | Docker uses Node 20 for building, now listed as end of life. Python 3.11 receives security fixes through October 2027. Verify ML package compatibility before moving Python. [Node.js](https://nodejs.org/en/about/eol) · [Python](https://devguide.python.org/versions/index.html) |

Backend import/start, Convex function execution, production-like integration, API authorization tests, model output, provider charges, dependency reachability, Python vulnerabilities, coverage, accessibility, page speed, restoration and deployment remain unmeasured. The Word report was inventoried via its companion summary, and its embedded content was outside the text-blob scan. No paid service, production endpoint, domain, hosted record or private document was used to verify these findings.
See the implementation and staging update in STATUS.md for evidence collected after this baseline.
