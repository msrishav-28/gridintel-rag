# GridIntel audit and delivery plan

## Current release decision — 10 December 2026

Railway deployment and paid hosting are on hold at the owner's request. The Vercel frontend serves the sign-in screen. The private Convex development deployment answered its document-page query. The frontend has no hosted FastAPI backend connected, so authenticated upload, OCR, retrieval and chat are unavailable on the public site. Earlier browser journeys used a local application server and private hosted Convex. [Hosted frontend](https://gridintel-smartops.vercel.app)

Railway Free provides 0.5 GB RAM per service and a 0.5 GB volume. The current local-model backend exceeded 2 GB of working memory on staging. Moving PaddleOCR alone leaves the embedder, reranker and reader on the backend. A free portfolio demonstration can run FastAPI locally with existing hardware and Convex within its free allowances. A hosted experiment could use Hugging Face CPU Basic with 2 cores, 16 GB RAM and 50 GB ephemeral disk. It would need sleep/cold-start handling and a tested way to restore the LanceDB index after storage loss. Limit such a trial to synthetic documents and local inference to avoid provider charges. Neither deployment nor a capacity test on Spaces has been performed. [Railway limits](https://docs.railway.com/pricing/plans) · [Spaces resources and lifecycle](https://huggingface.co/docs/hub/spaces-overview) · [Convex pricing](https://www.convex.dev/pricing)

On 11 December 2026, hosted CI passed the Linux image, native runtime, liveness, frontend and backend checks. Using an authenticated upload to a disposable stack, the local reader answered violet for the training cabinet and amber for the workshop cabinet. Both citations identified the uploaded Word 97 file and the matching row. This closes the earlier binary Word table failure. Paid hosting remains on hold. Persistent backend deployment, authoritative-data restoration, sustained target-hardware load and live qualification of enabled optional OCR providers remain release gates. [Hosted acceptance run](https://github.com/msrishav-28/gridintel-rag/actions/runs/48816018923)


5 December 2026 · Starting commit `52472da` · Phase 1–3 assessment

**Decision: keep the existing stack and hold public release.** The owner confirms this is a fresh project. The highest priorities are controlling who can access documents and making the app tell the truth when saving or indexing fails. No customer incident was observed. Historical browser credentials need private review before any deployment.

## Project map

POWERGRID SmartOps is a research assistant for people looking up grid operations material. A user adds a document or web page to the library, waits for it to be indexed, then asks a question and inspects the excerpts cited in the answer. The implementation and internship report summary support a knowledge-management and demonstration use case. They provide no measured demand, service-level commitment or authority to publish internal material.

| Moving part | Role and fitness | Cost and risk of the proposed work |
|---|---|---|
| React, Vite and Vercel | Keep the dashboard, library, chat and settings pages. The browser builds from its lockfile. Fix access, feedback and the broken lint command. | Small build changes. Medium effort for identity and user journeys. |
| FastAPI and Railway | Keep one Python service. It already coordinates parsing, retrieval and model calls. Fix permissions, startup and worker recovery. | Medium. Profile memory and cold start with the intended model before estimating hosting. |
| Convex | Keep document records, source files, jobs, conversations and preferences together. Enforce ownership and make write failures visible. | Medium to high. Permission rules affect every reader and writer, including direct database functions. |
| LanceDB | Keep the embedded search index. Require persistent storage and build a replacement index alongside the active one. | Medium. Rehearse disk capacity, restore and index switching. |
| AI and ingestion | Keep the provider adapter, OCR, optional vision and catalog runner. Bound outbound requests, validate citations and pin model revisions, particularly where remote code is trusted. | Medium. Provider availability, document sensitivity, memory and per-question cost require measurement. |
| Delivery and operations | Keep Vercel and Railway as the intended destinations. Repair the alternative container path and establish automated checks. | Medium. Hosting access, actual capacity, restore times and monthly costs remain unverified. |

The storage split has a practical purpose. Convex holds originals and application records. LanceDB serves similarity searches. Keeping both avoids rewriting ingestion and retrieval before there is evidence of a scale or cost problem. No replacement platform is proposed. Reassess only if a measured requirement exceeds the current design, with a side-by-side cost, reliability and transition case.

## Functional baseline and first milestone

The owner reports that none of the features worked in their use of the project. No feature has a demonstrated end-to-end pass in this audit. Treat the product as nonfunctional for planning purposes. The frontend compilation result measures buildability only.

The first implementation milestone is a working question answered from one uploaded synthetic PDF in a private test environment. Start the browser, API, real Convex test backend and persistent LanceDB from a clean checkout. Upload a two-page manual containing a distinctive fact on page two. Verify the file can be read back, the job finishes, the library lists the document after refresh and its indexed text contains that fact. Ask for the fact in the browser, confirm the returned answer and page-two citation against the PDF, then reload and reopen the saved exchange. Ask about an absent fact and verify the assistant acknowledges insufficient evidence. Record the first failing boundary, its error, and the observed result after each repair. Local diagnosis can proceed independently of the final sharing model. Access controls remain a release gate.

After that milestone, prove each remaining advertised capability separately: TXT and Word ingestion, scanned pages and diagrams, public web sources, catalog imports, dashboard counts, settings that change the next operation, provider outages, deletion and index recovery. Record format-specific results. A successful text PDF provides no evidence about OCR, web extraction or vision.

## Delivery order and acceptance

1. **Set the access rules.** Proposed first release assumption is one invited team with a shared library, personal chats and administrator-only library management and configuration. Confirm the intended sharing rules before implementing them. Privately identify and retire any still-valid historical credentials with owner approval. Remove privileged values from browser configuration. Require identity and role checks in FastAPI and Convex. Pass permission tests with two users and one administrator across reads, downloads, writes and search results.
2. **Establish a repeatable build and verification baseline.** Pin Python dependencies, select supported build runtimes, install lint locally and check Convex functions separately. Add CI for build, lint, tests, dependency and secret scanning. Prioritize the ten high frontend findings and audit the Python lock once resolved. Verify a clean install, container startup, actual page delivery, OCR dependencies and component readiness. Record initial measurements before changing each path.
3. **Make the library durable.** Propagate storage failures, validate optional fields at the Python/Convex boundary and add stable request identifiers for repeat operations. Persist job state with restart recovery. Build reindexes separately, verify counts and retrieval, then switch active indexes. Prove interrupted uploads can be retried, failed saves display a failure, and an incomplete rebuild leaves the previous index searchable.
4. **Verify answers and settings.** Constrain every web fetch and dependent request, enforce time and byte limits, and restrict external AI inputs to approved material. Make each visible setting affect its documented operation. Use a small synthetic question set with expected sources, unsupported questions and untrusted instructions inside documents. Measure citation accuracy, latency, provider failure behavior and spend limits.
5. **Rehearse on the existing stack.** Use isolated synthetic staging after account and budget verification. Measure memory, storage growth, API latency, page speed and accessibility. Exercise uploads, status, chat history, citations, permissions and mobile/keyboard flows. Restore files and metadata, rebuild the search index and switch back to a previous release. Record alerts, recovery time, monthly cost estimate and the owner's click-through results.
6. **Release and hand off.** Close critical/high items or document explicit exceptions under the charter. Prepare a runbook, architecture notes, licensed assets and a case study citing measured results. Obtain separate approval for production, paid services, live data changes and public materials. Use synthetic demo content. Defer screen sourcing and design research until a specific screen change is justified.

## Owner verification at staging

Open Knowledge Base and upload the supplied synthetic manual. Wait for completion, ask the supplied question in Chat, expand Sources and check its page against the manual. Reload and reopen the conversation. In a second test account confirm the first user's private chat is unavailable. During a supervised failed save, verify the screen reports failure and the previously saved value survives a reload.

## Boundaries and unknowns

The owner prefers the existing stack and reports no live use. New spending is assumed to be zero pending a budget decision. Private source material, model-provider permissions, retention, team roles and intended sharing remain to be confirmed before staging with anything sensitive. This audit created local documentation. Implementation, hosted changes and publication require the next charter decision. Details and reproducible baseline results are in [the evidence ledger](LEDGER.md).

## Implementation and staging update

On the updated Python runtime a private staging browser indexed a 200-page digital PDF in 163.4 seconds, retrieved and cited page 200, retained the chat, abstained on an absent fact and enforced reader restrictions. DOCX, text, duplicate handling and deletion passed. Public-web ingestion passed an earlier run. A subsequent connection timeout prompted a validated-address retry change. Twelve backend tests passed, including English scan, column and table fixtures. Frontend build, lint, Convex type checking and dependency advisory scans passed.

Railway and Modal have deployment definitions. Hosted startup, live provider inference, representative long scanned manuals, multi-user load and backup restoration remain release gates. No production deployment was triggered.

## Cross-store recovery and concurrent workload

Private Convex development functions and a single Windows backend were exercised with synthetic documents, real local CPU inference and a real browser. Four concurrent clients issued 12 list-and-query pairs. All answers cited the expected scanned final page. Median client time was 7.42 seconds and maximum 12.45 seconds. With eight clients and four query slots, 24 pairs passed, median 18.30 seconds and maximum 30.38 seconds. These are short warm runs using one identity and repeated questions. Capacity, latency and sustained resource use on the intended production hardware remain unmeasured.

A synthetic interruption after real index publication left metadata pending. Reconciliation completed it and the browser retrieved the scanned answer. Another interruption after vector deletion left durable deletion intent, and reconciliation removed the document from the library. A separate ASGI regression held an upload worker open and verified eight busy responses, retry headers, and admission after the worker finished. The latter isolates admission behavior with mocked storage. These checks supplement the 200-page digital PDF test. Live OCR provider calls and a full restore drill remain outstanding.

## Linux release preparation and source restoration, 6 December 2026

Private staging accepted the paginated library query and verified a second user cannot read or delete another user's conversation by ID. The browser also passed upload, answer, citation, history reload, duplicate, removal, Word, TXT and public URL acceptance. Clean npm installation reported zero known advisories; frontend lint, build and Convex typing passed. Fifteen backend tests passed on the Windows native runtime. Hosted answers now resolve explicit evidence IDs against retrieved passages, with local fallback on missing/unknown IDs. This verifies valid references; factual support still needs a human-labelled evaluation set.

A synthetic UTF-16 file was uploaded to private Convex storage. Its downloaded SHA-256 matched the source, and two reindexes into a fresh LanceDB directory left one retrievable passage. This exercises rebuilding a derived index while the source database is available. Total loss of the authoritative database requires a separate backup restore drill.

Playwright requires a matching browser binary and its OS libraries. The production image installs Chromium headless shell for optional browser ingestion and keeps its model and Lance configuration caches on writable storage. Linux uses the CPU torchvision wheel available for Python 3.12 in the official repository. CI now builds the image and checks native operators, headless browser execution, conversion of a binary Word file, liveness and serving the UI. [Playwright browser installation](https://playwright.dev/python/docs/browsers) · [PyTorch CPU wheels](https://download.pytorch.org/whl/cpu/torchvision/)

### Third-party distribution review

Before publishing a distributable image, retain the notices and revision-specific license files for the parser and models actually shipped or downloaded. PyMuPDF documents AGPL and commercial licensing options. The TinyRoBERTa reader model card lists CC BY 4.0, and the BGE-M3 and Florence community model cards list MIT. Record the chosen distribution path and required attribution in the release review. This inventory does not resolve the project's licensing decision. [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html) · [reader model card](https://huggingface.co/deepset/tinyroberta-squad2) · [BGE-M3 model card](https://huggingface.co/BAAI/bge-m3) · [Florence model card](https://huggingface.co/florence-community/Florence-2-base)

10 December follow-up. Home now reads six recent documents using the paginated API and labels counts by scope. The final frontend build and lint passed. The previous Linux build log ends during a cross-stage copy of Python packages. The revised Dockerfile installs packages directly into the final stage. Linux image acceptance remains open. WSL listed zero registered distributions and both disposable Debian setup attempts ended with download error 0x80072eff. The workspace contains no disposable Docker disk. No production deployment was triggered.
